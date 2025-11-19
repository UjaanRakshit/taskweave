"""SSRF guard for the HTTP task type.

Refuse to fetch a URL that resolves to a loopback, link-local (incl. the cloud
metadata endpoint 169.254.169.254), private, reserved, multicast, or unspecified
address, unless the task explicitly opts in with allow_private. Resolution checks
every address the host maps to so a hostname that points at a private IP is also
blocked. Pure: no request is made here.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

METADATA_IP = "169.254.169.254"


def _is_blocked(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_loopback
        or ip.is_link_local
        or ip.is_private
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def check_url(url: str, *, allow_private: bool = False, resolver: object = None) -> str | None:
    """Return an error message if the URL is unsafe to fetch, else None.

    resolver is an optional callable(host) -> list[str] of addresses, injectable
    for tests; defaults to DNS via getaddrinfo.
    """
    try:
        parsed = urlparse(url)
    except ValueError:
        return "url is not parseable"

    if parsed.scheme not in ("http", "https"):
        return f"scheme {parsed.scheme!r} is not allowed"
    host = parsed.hostname
    if not host:
        return "url has no host"
    if allow_private:
        return None

    resolve = resolver if callable(resolver) else _default_resolve
    try:
        addresses = resolve(host)
    except OSError:
        return f"cannot resolve host {host!r}"
    if not addresses:
        return f"cannot resolve host {host!r}"
    for ip_str in addresses:
        if _is_blocked(ip_str):
            return f"host {host!r} resolves to blocked address {ip_str}"
    return None


def _default_resolve(host: str) -> list[str]:
    return [str(info[4][0]) for info in socket.getaddrinfo(host, None)]
