from __future__ import annotations

import datetime as dt
import json

import pytest

from bankverify import rdap

BOOT = {
    "services": [
        [["example"], ["http://insecure.example/", "https://rdap.registry.example/v1"]],
        [["test", "co.test"], ["https://rdap.test-registry.example/"]],
        [["plain"], ["http://only-http.example/"]],
    ]
}


def test_base_for_picks_https_and_longest_match() -> None:
    assert rdap.base_for(BOOT, "oakmeadowbank.example") == "https://rdap.registry.example/v1/"
    assert rdap.base_for(BOOT, "x.co.test") == "https://rdap.test-registry.example/"
    with pytest.raises(rdap.RdapError):
        rdap.base_for(BOOT, "x.plain")
    with pytest.raises(rdap.RdapError):
        rdap.base_for(BOOT, "x.nowhere")


def test_lookup() -> None:
    seen: list[str] = []

    def get(url: str) -> bytes:
        seen.append(url)
        if url == rdap.BOOTSTRAP:
            return json.dumps(BOOT).encode()
        return json.dumps(
            {"events": [{"eventAction": "last changed", "eventDate": "2026-11-13T00:00:00Z"},
                        {"eventAction": "registration", "eventDate": "2026-11-11T22:30:00-05:00"}]}
        ).encode()  # fmt: skip

    assert rdap.lookup("harborlinetrust.example", get) == dt.date(2026, 11, 12)
    assert seen[-1] == "https://rdap.registry.example/v1/domain/harborlinetrust.example"
    assert rdap.registration_date({"events": []}) is None


def test_lookup_errors() -> None:
    def get(url: str) -> bytes:
        if url == rdap.BOOTSTRAP:
            return json.dumps(BOOT).encode()
        raise OSError("404")

    with pytest.raises(rdap.RdapError):
        rdap.lookup("gone.example", get)
