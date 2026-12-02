import gzip
import os
import pickle
import tempfile
import unittest

import utils.frozen as frozen
from utils.cache import load_json_gz, save_json_gz


class CacheFormatTests(unittest.TestCase):
    def test_json_gzip_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "cache.gz")
            payload = {"News": {"Demo": [{"url": "https://example.com/a.m3u8"}]}}
            save_json_gz(path, payload)
            self.assertEqual(load_json_gz(path, {}), payload)

    def test_pickle_file_is_not_deserialized(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "cache.gz")
            with gzip.open(path, "wb") as file:
                pickle.dump({"old": "format"}, file)
            self.assertEqual(load_json_gz(path, {"safe": True}), {"safe": True})

    def test_frozen_state_round_trip_is_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "frozen.gz")
            frozen._frozen.clear()
            frozen.mark_url_bad("https://example.com/a.m3u8")
            frozen.save(path)
            frozen._frozen.clear()
            frozen.load(path)
            self.assertIn("https://example.com/a.m3u8", frozen._frozen)


if __name__ == "__main__":
    unittest.main()
