import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("IPTV_API_SKIP_VERSION_CHECK", "1")

import service.app as service_app


class HlsProxyTests(unittest.TestCase):
    class _RunningProcess:
        def poll(self):
            return None

    def setUp(self):
        self.client = service_app.app.test_client()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

    def test_invalid_channel_id_is_rejected_before_any_work(self):
        response = self.client.get(r"/hls_proxy/..\..\secret")
        self.assertEqual(response.status_code, 400)

    def test_unknown_channel_is_not_started(self):
        with patch.object(service_app, "get_channel_data", return_value={}), patch.object(
            service_app, "start_hls_to_rtmp_async"
        ) as start:
            response = self.client.get("/hls_proxy/unknown")
        self.assertEqual(response.status_code, 404)
        start.assert_not_called()

    def test_capacity_error_is_still_reported(self):
        with patch.object(service_app, "get_channel_data", return_value={"url": "https://example.com/a"}), patch.object(
            service_app, "start_hls_to_rtmp_async",
            return_value={
                "accepted": False,
                "max_streams": 1,
                "active_count": 1,
                "starting_count": 0,
                "active_streams": ["other"],
                "starting_streams": [],
            },
        ):
            response = self.client.get("/hls_proxy/channel")
        self.assertEqual(response.status_code, 409)

    def test_missing_playlist_returns_retryable_503_without_waiting(self):
        with patch.object(service_app, "get_channel_data", return_value={"url": "https://example.com/a"}), patch.object(
            service_app, "start_hls_to_rtmp_async", return_value={"accepted": True}
        ), patch.object(service_app, "hls_temp_path", self.temp_dir.name), patch.object(
            service_app, "hls_running_streams", {}
        ):
            response = self.client.get("/hls_proxy/channel")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers.get("Retry-After"), "2")

    def test_ready_playlist_is_served(self):
        path = os.path.join(self.temp_dir.name, "channel.m3u8")
        with open(path, "w", encoding="utf-8") as file:
            file.write("#EXTM3U\n#EXTINF:3,\na.ts\n#EXTINF:3,\nb.ts\n#EXTINF:3,\nc.ts\n")
        with patch.object(service_app, "get_channel_data", return_value={"url": "https://example.com/a"}), patch.object(
            service_app, "hls_running_streams", {"channel": self._RunningProcess()}
        ), patch.object(service_app, "hls_temp_path", self.temp_dir.name):
            response = self.client.get("/hls_proxy/channel")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"#EXTM3U", response.data)

    def test_public_log_requests_are_rejected(self):
        response = self.client.get(
            "/log/result",
            environ_base={"REMOTE_ADDR": "203.0.113.10"},
        )
        self.assertEqual(response.status_code, 403)

    def test_cross_site_admin_requests_are_rejected(self):
        response = self.client.post(
            "/api/rtmp/shutdown",
            headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
