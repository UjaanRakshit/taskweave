"""SSRF guard unit tests.

We inject a fake resolver (host -> list of addresses) so the check is
deterministic and offline. check_url returns an error string when the URL is
unsafe to fetch, or None when it is allowed.
"""

from __future__ import annotations

from collections.abc import Callable

from core.ssrf import check_url


def _resolver(addr: str) -> Callable[[str], list[str]]:
    return lambda host: [addr]


def test_public_url_allowed() -> None:
    assert check_url("http://example.com/x", resolver=_resolver("93.184.216.34")) is None


def test_non_http_scheme_blocked() -> None:
    assert check_url("ftp://example.com/x", resolver=_resolver("93.184.216.34")) is not None


def test_loopback_blocked() -> None:
    assert check_url("http://localhost/x", resolver=_resolver("127.0.0.1")) is not None


def test_cloud_metadata_blocked() -> None:
    url = "http://metadata/latest/meta-data"
    assert check_url(url, resolver=_resolver("169.254.169.254")) is not None


def test_private_ranges_blocked() -> None:
    for addr in ("10.0.0.5", "192.168.1.10", "172.16.4.4"):
        assert check_url("http://host/x", resolver=_resolver(addr)) is not None


def test_private_allowed_when_opted_in() -> None:
    assert (
        check_url("http://host/x", allow_private=True, resolver=_resolver("10.0.0.5")) is None
    )
