import io
import os
import tempfile
import unittest
from collections import defaultdict
from contextlib import ExitStack
from unittest.mock import PropertyMock, patch

import utils.constants as constants
from utils.blacklist import (
    BlacklistRules,
    filter_blacklisted_channel_data,
    is_channel_url_blacklisted,
    is_url_blacklisted,
    load_blacklist_rules,
)
from utils.channel import (
    _TOTAL_URLS_CACHE,
    _WRITTEN_CONTENT_DIGESTS,
    append_data_to_info_data,
    format_channel_data,
    get_channel_data_from_file,
    write_channel_to_file,
)
from utils.config import config
from utils.tools import check_url_by_keywords


SAMPLE_CHANNEL = "示例影视频道"
SAMPLE_KEYWORD = "https://media.example.test/release/channel-a/"
SAMPLE_URL = SAMPLE_KEYWORD + "chunk-01.m3u8?token=abc"
SECOND_BLOCKED_URL = SAMPLE_KEYWORD + "other/index.m3u8"
OTHER_URL = "https://cdn.example.test/live/other.m3u8"
UNRELATED_URL = "https://cdn.example.test/live/unrelated.m3u8"


class BlacklistRuleLoadingTests(unittest.TestCase):
    def load(self, content: str) -> BlacklistRules:
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "blacklist.txt")
            with open(path, "w", encoding="utf-8") as file:
                file.write(content)
            return load_blacklist_rules(path)

    def test_channel_scoped_rule_matches_only_that_channel_and_url_part(self):
        rules = self.load(
            f"# comment\n{SAMPLE_CHANNEL},{SAMPLE_KEYWORD}\n"
            f"频道甲，/private/path/\n"
            f"{SAMPLE_CHANNEL},{SAMPLE_KEYWORD}\n"
        )
        self.assertEqual(len(rules), 2)
        self.assertTrue(rules.is_blocked(SAMPLE_URL, SAMPLE_CHANNEL))
        self.assertTrue(rules.is_blocked(SECOND_BLOCKED_URL, SAMPLE_CHANNEL))
        self.assertFalse(rules.is_blocked(SAMPLE_URL, "另一个频道"))
        self.assertFalse(rules.is_blocked(UNRELATED_URL, SAMPLE_CHANNEL))
        self.assertTrue(rules.is_blocked("https://x.test/private/path/a.m3u8", "频道甲"))
        self.assertFalse(rules.is_blocked("https://x.test/private/path/a.m3u8", SAMPLE_CHANNEL))
        self.assertTrue(is_url_blacklisted(SAMPLE_URL, rules, SAMPLE_CHANNEL))
        self.assertFalse(is_url_blacklisted(SAMPLE_URL, rules, "另一个频道"))
        self.assertTrue(is_channel_url_blacklisted(SAMPLE_URL, rules, SAMPLE_CHANNEL))
        self.assertTrue(check_url_by_keywords(SAMPLE_URL, rules, SAMPLE_CHANNEL))

    def test_global_keyword_remains_global_and_legacy_list_is_supported(self):
        rules = self.load("/audio/\nhttp://example.com/blocked.m3u8\n")
        self.assertEqual(len(rules), 2)
        self.assertTrue(rules.is_blocked("https://a.test/audio/list.m3u8", "任何频道"))
        self.assertTrue(rules.is_blocked("http://example.com/blocked.m3u8?x=1", "任何频道"))
        self.assertFalse(rules.is_blocked(UNRELATED_URL, SAMPLE_CHANNEL))
        self.assertFalse(is_channel_url_blacklisted("https://a.test/audio/list.m3u8", rules, "任何频道"))
        self.assertTrue(check_url_by_keywords("https://a.test/audio/list.m3u8", ["/audio/"]))

    def test_comments_blank_values_annotations_and_url_with_comma(self):
        rules = self.load(
            f"{SAMPLE_CHANNEL}, {SAMPLE_KEYWORD}$这是说明\n"
            ",https://x.test/only-global-path/\n"
            "https://example.com/path,a.m3u8\n"
            "# ignored,https://ignored.example/\n"
        )
        self.assertEqual(len(rules), 3)
        self.assertTrue(rules.is_blocked(SAMPLE_URL, SAMPLE_CHANNEL))
        self.assertTrue(rules.is_blocked("https://x.test/only-global-path/a.m3u8", "任意频道"))
        self.assertTrue(rules.is_blocked("https://example.com/path,a.m3u8", "任意频道"))


class BlacklistChannelFilteringTests(unittest.TestCase):
    def rules(self):
        return BlacklistRules(channel_keywords={SAMPLE_CHANNEL: [SAMPLE_KEYWORD]})

    def test_append_blocks_scoped_url_in_subscribe_results_but_not_other_channel(self):
        rules = self.rules()
        data = {}
        sampled = {"url": SAMPLE_URL, "origin": "subscribe", "ipv_type": "ipv4"}
        allowed = {"url": OTHER_URL, "origin": "subscribe", "ipv_type": "ipv4"}
        append_data_to_info_data(
            data, "影视", SAMPLE_CHANNEL, [dict(sampled), dict(allowed)],
            origin="subscribe", blacklist=rules, skip_validation=True,
        )
        self.assertEqual([item["url"] for item in data["影视"][SAMPLE_CHANNEL]], [OTHER_URL])
        append_data_to_info_data(
            data, "影视", "另一个频道", [dict(sampled)],
            origin="subscribe", blacklist=rules, skip_validation=True,
        )
        self.assertEqual([item["url"] for item in data["影视"]["另一个频道"]], [SAMPLE_URL])

    def test_whitelisted_url_is_removed_only_for_the_scoped_channel(self):
        rules = self.rules()
        data = {}
        item = format_channel_data(SAMPLE_URL, "whitelist")
        append_data_to_info_data(
            data, "影视", SAMPLE_CHANNEL, [dict(item)],
            whitelist_maps=None, blacklist=rules, skip_validation=True,
        )
        self.assertEqual(data["影视"][SAMPLE_CHANNEL], [])
        append_data_to_info_data(
            data, "影视", "另一个频道", [dict(item)],
            whitelist_maps=None, blacklist=rules, skip_validation=True,
        )
        self.assertEqual([url["url"] for url in data["影视"]["另一个频道"]], [SAMPLE_URL])

    def test_global_keyword_does_not_override_whitelist_but_scoped_rule_does(self):
        data = {}
        item = format_channel_data(SAMPLE_URL, "whitelist")
        append_data_to_info_data(
            data, "影视", SAMPLE_CHANNEL, [dict(item)],
            blacklist=[SAMPLE_KEYWORD], skip_validation=True,
        )
        self.assertEqual([url["url"] for url in data["影视"][SAMPLE_CHANNEL]], [SAMPLE_URL])
        data = {}
        append_data_to_info_data(
            data, "影视", SAMPLE_CHANNEL, [dict(item)],
            blacklist=self.rules(), skip_validation=True,
        )
        self.assertEqual(data["影视"][SAMPLE_CHANNEL], [])

    def test_whitelist_section_entries_are_scoped_filtered_before_source_parse(self):
        channels = defaultdict(lambda: defaultdict(list))
        whitelist_maps = ({SAMPLE_CHANNEL: [SAMPLE_URL]}, {})
        get_channel_data_from_file(
            channels,
            io.StringIO(f"影视,#genre#\n{SAMPLE_CHANNEL},{UNRELATED_URL}\n"),
            whitelist_maps,
            self.rules(),
            local_data={},
            hls_data={},
        )
        self.assertNotIn(SAMPLE_URL, [item["url"] for item in channels["影视"][SAMPLE_CHANNEL]])

    def test_final_boundary_filter_and_cache_filter(self):
        rules = self.rules()
        data = {
            "影视": {
                SAMPLE_CHANNEL: [
                    {"url": SAMPLE_URL, "origin": "subscribe"},
                    {"url": OTHER_URL, "origin": "subscribe"},
                    {"url": SAMPLE_URL, "origin": "whitelist"},
                ],
                "另一个频道": [{"url": SAMPLE_URL, "origin": "whitelist"}],
            }
        }
        filtered = filter_blacklisted_channel_data(data, rules)
        self.assertEqual([item["url"] for item in filtered["影视"][SAMPLE_CHANNEL]], [OTHER_URL])
        self.assertEqual(filtered["影视"]["另一个频道"], [{"url": SAMPLE_URL, "origin": "whitelist"}])
        # The input remains available to the caller unchanged.
        self.assertEqual(len(data["影视"][SAMPLE_CHANNEL]), 3)
        self.assertEqual(filter_blacklisted_channel_data(None, rules), None)


class BlacklistOutputTests(unittest.TestCase):
    def setUp(self):
        _TOTAL_URLS_CACHE.clear()
        _WRITTEN_CONTENT_DIGESTS.clear()

    def tearDown(self):
        _TOTAL_URLS_CACHE.clear()
        _WRITTEN_CONTENT_DIGESTS.clear()

    @staticmethod
    def item(item_id: str, url: str, origin: str) -> dict:
        return {
            "id": item_id, "url": url, "host": "example.com", "date": None,
            "delay": 10, "speed": 5, "resolution": "1920x1080", "origin": origin,
            "ipv_type": "ipv4", "location": None, "isp": None, "headers": None,
            "catchup": None, "tvg_logo": None, "extra_info": "", "supply": False,
        }

    def test_final_result_txt_applies_scoped_rule_even_to_whitelist_origin(self):
        data = {
            "影视": {
                SAMPLE_CHANNEL: [
                    self.item("1", SAMPLE_URL, "whitelist"),
                    self.item("2", OTHER_URL, "subscribe"),
                ],
                "另一个频道": [self.item("3", SAMPLE_URL, "whitelist")],
            }
        }
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            blacklist = os.path.join(directory, "blacklist.txt")
            with open(blacklist, "w", encoding="utf-8") as file:
                file.write(f"{SAMPLE_CHANNEL},{SAMPLE_KEYWORD}\n")
            stack.enter_context(patch.object(constants, "blacklist_path", blacklist))
            stack.enter_context(patch.object(constants, "ipv4_result_path", os.path.join(directory, "ipv4.txt")))
            stack.enter_context(patch.object(constants, "ipv6_result_path", os.path.join(directory, "ipv6.txt")))
            final_file = os.path.join(directory, "result.txt")
            values = {
                "open_epg": False, "open_update_time": False, "update_time_position": "top",
                "open_url_info": False, "open_subscribe_logo": True, "open_subscribe_epg": False,
                "open_headers": True, "open_unmatch_category": False,
                "open_auto_disable_source": False, "user_agent": "",
                "logo_url": "https://example.com/logos", "logo_type": "png",
                "cdn_url": "", "urls_limit": 10, "final_file": final_file,
                "rtmp_available": False,
            }
            for name, value in values.items():
                stack.enter_context(patch.object(type(config), name, new=PropertyMock(return_value=value)))
            stack.enter_context(patch("utils.channel.get_public_url", return_value="http://localhost"))
            stack.enter_context(patch("utils.tools.get_logo_url", return_value="https://example.com/logos"))
            self.assertTrue(write_channel_to_file(data, skip_print=True, is_last=True))
            with open(final_file, encoding="utf-8") as file:
                content = file.read()
        self.assertNotIn(f"{SAMPLE_CHANNEL},{SAMPLE_URL}", content)
        self.assertIn(f"{SAMPLE_CHANNEL},{OTHER_URL}", content)
        self.assertIn(f"另一个频道,{SAMPLE_URL}", content)


if __name__ == "__main__":
    unittest.main()
