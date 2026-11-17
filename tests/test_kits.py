from __future__ import annotations

from pathlib import Path

import pytest

from bankverify import kits
from bankverify.page import extract

from .conftest import page


def test_bundled_kit_is_sourced(bundled_kits: list[kits.Kit]) -> None:
    (k,) = bundled_kits
    assert k.id == "emendy-fake-bank-2026"
    assert k.sources[0]["url"].startswith("https://threatlabs.netskope.com/")
    assert len(k.domains) == 29 and "251480576" in k.routing_numbers


def test_page_match_is_high(bundled_kits: list[kits.Kit]) -> None:
    f = extract(page("meridian-crest-bank.html"), "Meridian Crest Bank")
    (hit,) = kits.match(bundled_kits, facts=f)
    assert hit.confidence == "high"
    assert hit.strong_kinds == ["taglines", "routing_numbers", "phones"]


def test_domain_and_subdomain_match(bundled_kits: list[kits.Kit]) -> None:
    (hit,) = kits.match(bundled_kits, domain="https://www.qtbnk.com/about")
    assert hit.matched["domains"] == ["qtbnk.com"] and hit.confidence == "medium"
    (hit,) = kits.match(bundled_kits, domain="bank.firstcp.live")
    assert hit.matched["tlds"] == ["live"]
    (hit,) = kits.match(bundled_kits, domain="x.ubnazionale.live.loadingloading.com.ng")
    assert hit.matched["domains"]


def test_tld_alone_is_not_a_match(bundled_kits: list[kits.Kit]) -> None:
    assert kits.match(bundled_kits, domain="harmless-bakery.sbs") == []
    assert kits.match(bundled_kits) == []
    f = extract(page("oakmeadow-bank.html"))
    assert kits.match(bundled_kits, facts=f, routing="071903181") == []


def test_routing_and_phone_inputs(bundled_kits: list[kits.Kit]) -> None:
    (hit,) = kits.match(bundled_kits, routing="981480576", phone="1 (800) BANKING")
    assert hit.strong_kinds == ["routing_numbers", "phones"]


def test_custom_kit_file(tmp_path: Path) -> None:
    p = tmp_path / "k.toml"
    p.write_text('[[kit]]\nid = "x"\ntitle = "t"\n[kit.indicators]\nstrings = ["abc"]\n')
    with pytest.raises(ValueError):
        kits.load(p)
    p.write_text(
        '[[kit]]\nid = "x"\ntitle = "t"\n[[kit.sources]]\nurl = "https://example.org/r"\n'
        '[kit.indicators]\nstrings = ["Totally Real Bank Script v2"]\n'
    )
    (k,) = kits.load(p)
    (hit,) = kits.match([k], facts=extract("<p>totally real bank script V2</p>"))
    assert hit.matched["strings"] == ["Totally Real Bank Script v2"]
