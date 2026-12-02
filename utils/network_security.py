import ipaddress
import socket
from urllib.parse import urlsplit


def is_http_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except (TypeError, ValueError):
        return False
    return parts.scheme.lower() in {"http", "https"} and bool(parts.hostname)


def is_public_http_url(url: str, resolver=socket.getaddrinfo) -> bool:
    """Reject non-HTTP URLs and hosts resolving to non-public addresses."""
    if not is_http_url(url):
        return False
    parts = urlsplit(url)
    host = parts.hostname
    if not host:
        return False
    try:
        port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
        addresses = resolver(host, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError):
        return False
    if not addresses:
        return False
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address[4][0])
        except (IndexError, TypeError, ValueError):
            return False
        if not ip.is_global:
            return False
    return True
