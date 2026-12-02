import asyncio
import gzip
import unittest
from unittest.mock import patch

from updates.epg.request import _normalize_epg_content, parse_epg
from utils.network_security import is_http_url, is_public_http_url
from utils.requests.async_tools import _read_limited
from utils.xml_safety import parse_xml


class FakeContent:
    def __init__(self, chunks):
        self.chunks = chunks

    async def iter_chunked(self, _size):
        for chunk in self.chunks:
            yield chunk


class FakeResponse:
    def __init__(self, chunks, content_length=None):
        self.headers = {"Content-Length": str(content_length)} if content_length is not None else {}
        self.content = FakeContent(chunks)


class NetworkSafetyTests(unittest.TestCase):
    def test_private_addresses_are_rejected(self):
        self.assertFalse(is_public_http_url("http://127.0.0.1/a"))
        self.assertFalse(is_public_http_url("http://[::1]/a"))
        self.assertTrue(is_http_url("https://example.com/a"))
        self.assertFalse(is_http_url("file:///etc/passwd"))

    def test_public_resolution_is_accepted(self):
        def resolver(host, port, type):
            return [(2, 1, 6, "", ("93.184.216.34", port))]

        self.assertTrue(is_public_http_url("https://example.com/a", resolver=resolver))

    def test_read_limit_rejects_content_length_and_stream_overflow(self):
        with self.assertRaises(ValueError):
            asyncio.run(_read_limited(FakeResponse([b"12345"], content_length=5), 4))
        with self.assertRaises(ValueError):
            asyncio.run(_read_limited(FakeResponse([b"12", b"345"]), 4))


class XmlSafetyTests(unittest.TestCase):
    def test_entity_declarations_are_rejected(self):
        with self.assertRaises(ValueError):
            parse_xml('<!DOCTYPE tv [<!ENTITY x "y">]><tv>&x;</tv>')

    def test_epg_parser_returns_empty_for_dtd(self):
        channels, programmes = parse_epg(
            '<!DOCTYPE tv [<!ENTITY x "y">]><tv><channel id="1"><display-name>&x;</display-name></channel></tv>'
        )
        self.assertEqual(channels, {})
        self.assertEqual(dict(programmes), {})

    def test_epg_gzip_expansion_is_bounded(self):
        payload = gzip.compress(b"<tv>" + b"a" * 100 + b"</tv>")
        with patch("updates.epg.request.MAX_EPG_XML_BYTES", 10):
            with self.assertRaises(ValueError):
                _normalize_epg_content(payload)


if __name__ == "__main__":
    unittest.main()
