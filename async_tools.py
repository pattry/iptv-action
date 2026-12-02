import asyncio
import ssl
from urllib.parse import urljoin

import certifi
from aiohttp import ClientSession, ClientTimeout

from utils.config import config
from utils.i18n import t
from utils.network_security import is_http_url, is_public_http_url
from utils.requests.tools import headers as default_headers
from utils.retry import max_retries


SSL_CONTEXT = ssl.create_default_context()
SSL_CONTEXT.load_verify_locations(cafile=certifi.where())

DEFAULT_MAX_RESPONSE_BYTES = 20 * 1024 * 1024
MAX_REDIRECTS = 4
_READ_CHUNK_SIZE = 64 * 1024


def merge_headers(headers_override=None):
    result = default_headers.copy()
    if headers_override:
        result.update({key: value for key, value in headers_override.items() if value is not None})
    return result


async def _read_limited(response, max_bytes: int) -> bytes:
    content_length = response.headers.get("Content-Length")
    if content_length:
        try:
            length = int(content_length)
        except (TypeError, ValueError):
            length = None
        if length is not None and length > max_bytes:
            raise ValueError("Response too large")
    chunks = []
    total = 0
    async for chunk in response.content.iter_chunked(_READ_CHUNK_SIZE):
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("Response too large")
        chunks.append(chunk)
    return b"".join(chunks)


async def _fetch_once(
    session: ClientSession,
    url: str,
    *,
    headers,
    timeout,
    as_bytes: bool,
    max_bytes: int,
    allow_private: bool,
    raise_for_status: bool,
):
    current_url = url
    for _ in range(MAX_REDIRECTS + 1):
        if not is_http_url(current_url):
            raise ValueError("Only HTTP(S) URLs are supported")
        if not allow_private and not await asyncio.to_thread(is_public_http_url, current_url):
            raise ValueError("URL resolves to a non-public address")

        async with session.get(
            current_url,
            headers=headers,
            proxy=config.http_proxy or None,
            ssl=SSL_CONTEXT,
            timeout=timeout,
            allow_redirects=False,
        ) as response:
            if response.status in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                if not location:
                    raise ValueError("Redirect without Location")
                current_url = urljoin(current_url, location)
                continue
            if raise_for_status:
                response.raise_for_status()
            payload = await _read_limited(response, max_bytes)
            return payload if as_bytes else payload.decode("utf-8", errors="replace")
    raise ValueError("Too many redirects")


async def fetch_first(
        session: ClientSession,
        candidates: list[str],
        name: str,
        headers=None,
        timeout: int | float | None = None,
        as_bytes: bool = False,
        raise_for_status: bool = True,
        require_content: bool = False,
        reporter=None,
        max_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        allow_private: bool = True,
):
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    last_error = None
    request_timeout = ClientTimeout(total=timeout or config.request_timeout)
    for attempt in range(max_retries):
        await asyncio.sleep(1)
        for url in candidates:
            try:
                content = await _fetch_once(
                    session,
                    url,
                    headers=headers,
                    timeout=request_timeout,
                    as_bytes=as_bytes,
                    max_bytes=max_bytes,
                    allow_private=allow_private,
                    raise_for_status=raise_for_status,
                )
                if require_content and not content:
                    raise ValueError("Empty response")
                return content
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_error = exc
        if name and attempt < max_retries - 1:
            message = t("msg.failed_retrying_count").format(name=name, count=attempt + 1)
            if reporter:
                reporter.warning(
                    "request.retrying",
                    message,
                    phase="fetch",
                    url=name,
                    attempt=attempt + 1,
                )
            else:
                print(message, flush=True)
    if last_error:
        raise Exception(t("msg.failed_retry_max").format(name=name)) from last_error
    return b"" if as_bytes else ""


async def check_ipv6_support_async(reporter=None):
    url = "https://ipv6.tokyo.test-ipv6.com/ip/?callback=?&testdomain=test-ipv6.com&testname=test_aaaa"
    if reporter:
        reporter.info("network.ipv6.checking", t("msg.check_ipv6_support"), phase="prepare")
    else:
        print(t("msg.check_ipv6_support"))
    try:
        async with ClientSession(trust_env=True) as session:
            async with session.get(
                    url,
                    proxy=config.http_proxy or None,
                    ssl=SSL_CONTEXT,
                    timeout=ClientTimeout(total=10),
            ) as response:
                if response.status == 200:
                    if reporter:
                        reporter.info("network.ipv6.supported", t("msg.ipv6_supported"), phase="prepare")
                    else:
                        print(t("msg.ipv6_supported"))
                    return True
    except asyncio.CancelledError:
        raise
    except Exception:
        pass
    if reporter:
        reporter.warning("network.ipv6.unsupported", t("msg.ipv6_not_supported"), phase="prepare")
    else:
        print(t("msg.ipv6_not_supported"))
    return False
