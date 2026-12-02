import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("IPTV_API_SKIP_VERSION_CHECK", "1")

from service.app import _ready_hls_playlist
from utils.hls_paths import HLS_DIR_ENV, resolve_hls_paths


class HlsPathTests(unittest.TestCase):
    def test_default_and_environment_paths_use_the_same_directory(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(HLS_DIR_ENV, None)
            default, default_root = resolve_hls_paths("output/runtime/nginx/temp/hls")
        self.assertTrue(default.endswith(os.path.join("output", "runtime", "nginx", "temp", "hls")))
        self.assertEqual(default_root, os.path.dirname(default))

        with patch.dict(os.environ, {HLS_DIR_ENV: "/tmp/hls"}):
            configured, root = resolve_hls_paths("ignored")
        self.assertEqual(configured, os.path.abspath("/tmp/hls"))
        self.assertEqual(root, os.path.dirname(os.path.abspath("/tmp/hls")))

    def test_templates_use_the_shared_placeholders(self):
        root = Path(__file__).resolve().parents[1]
        for relative in ("nginx.conf.template", "service/nginx.conf.template"):
            content = (root / relative).read_text(encoding="utf-8")
            self.assertIn("${HLS_PATH}", content)
            self.assertIn("${HLS_ROOT}", content)

    def test_playlist_waits_for_at_least_three_segments(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "channel.m3u8")
            with open(path, "w", encoding="utf-8") as file:
                file.write("#EXTM3U\n#EXTINF:3,\nsegment1.ts\n")
            self.assertIsNone(_ready_hls_playlist(path))
            with open(path, "a", encoding="utf-8") as file:
                file.write("#EXTINF:3,\nsegment2.ts\n#EXTINF:3,\nsegment3.ts\n")
            self.assertIsNotNone(_ready_hls_playlist(path))


if __name__ == "__main__":
    unittest.main()
