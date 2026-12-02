import os
import tempfile
import unittest

from utils.channel_repository import (
    ensure_channel_repository,
    list_channel_results,
    sync_channel_snapshot,
)
from utils.identity import stable_channel_id


def item(url, speed=5.0):
    return {
        "url": url,
        "origin": "subscribe",
        "ipv_type": "ipv4",
        "speed": speed,
        "delay": 10,
        "resolution": "1280x720",
        "valid": True,
        "tested_at": 1.0,
    }


class ChannelSnapshotSyncTests(unittest.TestCase):
    def test_sync_upserts_changed_rows_and_deletes_only_stale_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = os.path.join(directory, "results.db")
            ensure_channel_repository(db_path)
            channel_key = stable_channel_id("News", "Demo")
            first = item("https://example.com/a.m3u8", speed=4.0)
            base = {"News": {"Demo": [first]}}
            sync_channel_snapshot(db_path, base, {"News": {"Demo": [first]}}, base)

            rows = list_channel_results(db_path, channel_key)
            self.assertEqual([row["url"] for row in rows], ["https://example.com/a.m3u8"])

            second = item("https://example.com/b.m3u8", speed=6.0)
            base = {"News": {"Demo": [first, second]}}
            sync_channel_snapshot(db_path, base, {"News": {"Demo": [second]}}, {"News": {"Demo": [second]}})

            rows = {row["url"]: row for row in list_channel_results(db_path, channel_key)}
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows["https://example.com/a.m3u8"]["speed"], 4.0)
            self.assertEqual(rows["https://example.com/b.m3u8"]["speed"], 6.0)

            base = {"News": {"Demo": [second]}}
            sync_channel_snapshot(db_path, base, {"News": {"Demo": [second]}}, {"News": {"Demo": [second]}})
            rows = list_channel_results(db_path, channel_key)
            self.assertEqual([row["url"] for row in rows], ["https://example.com/b.m3u8"])


if __name__ == "__main__":
    unittest.main()
