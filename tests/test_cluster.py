from __future__ import annotations

import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from bankverify.cluster import Sighting, cluster
from bankverify.page import PageFacts, extract

from .conftest import page


def sightings() -> list[Sighting]:
    return [
        Sighting("s1", "2026-10-27", "harborlinetrust.example", "Harborline Trust",
                 facts=extract(page("harborline-trust.html"), "Harborline Trust")),
        Sighting("s2", "2026-11-02", "meridiancrestbank.example", "Meridian Crest Bank",
                 facts=extract(page("meridian-crest-bank.html"), "Meridian Crest Bank")),
        Sighting("s3", "2026-11-04", "copperfieldtrust.example", "Copperfield Trust", phone="1-800-BANKING"),
        Sighting("s4", "2026-11-05", "oakmeadowbank.example", "Oakmeadow Bank",
                 facts=extract(page("oakmeadow-bank.html"), "Oakmeadow Bank")),
    ]  # fmt: skip


def test_kit_copies_cluster_and_real_bank_stays_out() -> None:
    (c,) = cluster(sightings())
    j = c.to_json()
    assert j["members"] == ["s1", "s2", "s3"]
    assert j["first_seen"] == "2026-10-27" and j["last_seen"] == "2026-11-04"
    assert {"routing", "phone", "sentence", "template"} <= set(j["links"])


def test_ignore_and_min_size() -> None:
    only_phone = [Sighting("a", phone="1-800-BANKING"), Sighting("b", phone="1-800-BANKING"), Sighting("c")]
    assert [c.to_json()["members"] for c in cluster(only_phone)] == [["a", "b"]]
    assert cluster(only_phone, ignore=[("phone", "8002265464")]) == []
    assert len(cluster(only_phone, min_size=1)) == 2
    with pytest.raises(ValueError):
        cluster(only_phone, template_bits=8)


def _facts(h: int) -> PageFacts:
    return PageFacts("", "", 0, [], [], [], [], [], [], template_hash=h)


@given(st.integers(1, 2**64 - 1), st.lists(st.integers(0, 63), max_size=6, unique=True))
def test_banding_never_misses_within_threshold(h: int, flips: list[int]) -> None:
    g = h
    for b in flips:
        g ^= 1 << b
    if g == 0:
        return
    out = cluster([Sighting("a", facts=_facts(h)), Sighting("b", facts=_facts(g))], template_bits=6)
    assert len(out) == 1


def test_far_hashes_do_not_link() -> None:
    rng = random.Random(7)
    items = [Sighting(str(i), facts=_facts(rng.getrandbits(64) | 1)) for i in range(300)]
    assert cluster(items) == []
