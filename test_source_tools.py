import os
import tempfile
import unittest

from utils import constants
from utils.tools import disable_urls_in_file, get_name_value


class SourceToolTests(unittest.TestCase):
    def test_open_headers_false_keeps_entries_and_drops_headers(self):
        content = """#EXTM3U
#EXTINF:-1 user-agent="VLC",Channel A
http://example.com/a.m3u8
#EXTINF:-1,Channel B
http://example.com/b.m3u8
"""
        items = get_name_value(content, constants.multiline_m3u_pattern, open_headers=False)
        self.assertEqual([item["name"] for item in items], ["Channel A", "Channel B"])
        self.assertNotIn("headers", items[0])

    def test_auto_disable_preserves_header_options(self):
        content = "http://example.com/a.m3u8 UA=VLC/3.0\n"
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "subscribe.txt")
            with open(path, "w", encoding="utf-8") as file:
                file.write(content)
            result = disable_urls_in_file(path, ["http://example.com/a.m3u8"])
            with open(path, encoding="utf-8") as file:
                saved = file.read()
        self.assertEqual(result["disabled"], 1)
        self.assertIn("UA=VLC/3.0", saved)
        self.assertTrue(saved.startswith("# http://example.com/a.m3u8"))

    def test_saved_source_filename_does_not_expose_path_tokens(self):
        from utils.tools import sanitize_filename_from_url

        name = sanitize_filename_from_url("https://example.com/sub/SECRET_TOKEN/playlist.m3u8")
        self.assertNotIn("SECRET_TOKEN", name)
        self.assertIn("example.com", name)

    def test_add_port_does_not_duplicate_credentials(self):
        from utils.tools import add_port_to_url

        self.assertEqual(
            add_port_to_url("https://user:pass@example.com/live", 8080),
            "https://user:pass@example.com:8080/live",
        )


if __name__ == "__main__":
    unittest.main()
