from __future__ import annotations

import dataclasses
import datetime as dt
import json

import pytest

from bankverify import kits
from bankverify.fedach import RoutingDirectory
from bankverify.page import extract
from bankverify.registry import Registry, from_csv
from bankverify.verify import Claim, verify

from .conftest import EX, TODAY, page


def run(claim: Claim, reg: Registry, directory: RoutingDirectory, k: list[kits.Kit]) -> tuple[str, set[str]]:
    r = verify(claim, registry=reg, directory=directory, kits=k, today=TODAY)
    json.dumps(r.to_json(), default=str)
    return r.disposition, {f.rule for f in r.findings}


def claims() -> list[dict[str, str]]:
    return [json.loads(x) for x in (EX / "claims.jsonl").read_text().splitlines() if x.strip()]


def as_claim(row: dict[str, str]) -> Claim:
    facts = (
        extract(page(row["html_file"].split("/")[-1]), row.get("name", "")) if "html_file" in row else None
    )
    reg = dt.date.fromisoformat(row["registered"]) if "registered" in row else None
    return Claim(
        id=row["id"],
        name=row.get("name", ""),
        routing=row.get("routing", ""),
        website=row.get("website", ""),
        phone=row.get("phone", ""),
        registered=reg,
        page=facts,
    )


EXPECTED = {
    "c1-real": ("consistent", set()),
    "c2-kit": (
        "likely_fake",
        {"BV-KIT", "BV-RTN-UNLISTED", "BV-FDIC-CLAIM", "BV-DOMAIN-AGE", "BV-LOGIN-UNLISTED", "BV-RTN-SERIES"},
    ),
    "c3-lookalike": ("likely_fake", {"BV-DOMAIN-LOOKALIKE", "BV-NAME-DOMAIN"}),
    "c4-wrong-name": ("likely_fake", {"BV-RTN-NAME", "BV-DOMAIN-UNLISTED"}),
    "c5-bad-check-digit": ("invalid", {"BV-RTN-CHECKSUM", "BV-RTN-SERIES", "BV-KIT"}),
    "c6-renumbered": ("consistent", {"BV-RTN-RENUMBERED"}),
}


@pytest.mark.parametrize("row", claims(), ids=lambda r: r["id"])
def test_example_claims(
    row: dict[str, str], reg: Registry, directory: RoutingDirectory, bundled_kits: list[kits.Kit]
) -> None:
    want_disp, want_rules = EXPECTED[row["id"]]
    disp, rules = run(as_claim(row), reg, directory, bundled_kits)
    assert disp == want_disp
    assert want_rules <= rules


def test_no_sources_and_empty_claim() -> None:
    r = verify(Claim(name="Oakmeadow Bank"))
    assert r.disposition == "unverified" and r.findings[0].rule == "BV-NO-SOURCES"
    with pytest.raises(ValueError):
        verify(Claim())


def test_name_only(reg: Registry) -> None:
    assert verify(Claim(name="Oakmeadow Bank"), registry=reg).disposition == "consistent"
    r = verify(Claim(name="Nowhere Bank"), registry=reg)
    assert [f.rule for f in r.findings] == ["BV-NAME-UNLISTED"]


def test_domain_on_file_for_someone_else(reg: Registry) -> None:
    r = verify(Claim(name="Harbor Point Savings", website="oakmeadowbank.example"), registry=reg)
    assert r.disposition == "unverified"
    assert [f.rule for f in r.findings] == ["BV-DOMAIN-NAME"]


def test_named_bank_without_website_on_file() -> None:
    reg = from_csv(["id,name,website", "x1,Quiet Valley Bank,"])
    r = verify(Claim(name="Quiet Valley Bank", website="quietvalleybank.example"), registry=reg)
    (f,) = [f for f in r.findings if f.rule == "BV-NAME-DOMAIN"]
    assert f.severity == "warn"


def test_domain_age_thresholds(reg: Registry) -> None:
    base = Claim(name="Oakmeadow Bank", website="oakmeadowbank.example")
    for days, sev in ((5, "high"), (45, "warn"), (400, None)):
        c = dataclasses.replace(base, registered=TODAY - dt.timedelta(days=days))
        got = [f.severity for f in verify(c, registry=reg, today=TODAY).findings if f.rule == "BV-DOMAIN-AGE"]
        assert got == ([sev] if sev else [])


def test_page_shows_other_routing(reg: Registry, directory: RoutingDirectory) -> None:
    facts = extract(page("oakmeadow-bank.html"))
    c = Claim(name="Oakmeadow Bank", routing="011109521", website="oakmeadowbank.example", page=facts)
    r = verify(c, registry=reg, directory=directory)
    rules = {f.rule for f in r.findings}
    assert {"BV-PAGE-RTN", "BV-RTN-NAME"} <= rules


def test_phone_differs_is_info_only(reg: Registry, directory: RoutingDirectory) -> None:
    c = Claim(name="Oakmeadow Bank", routing="071903181", phone="555-555-0199")
    r = verify(c, registry=reg, directory=directory)
    assert r.disposition == "consistent"
    assert [f.rule for f in r.findings] == ["BV-RTN-PHONE"]


def test_bad_inputs(reg: Registry) -> None:
    assert verify(Claim(routing="12-34"), registry=reg).disposition == "invalid"
    r = verify(Claim(website="http://"), registry=reg)
    assert [f.rule for f in r.findings] == ["BV-DOMAIN-FORMAT"]
    trav = "8000000" + "0"
    from bankverify.aba import check_digit

    r = verify(Claim(routing=trav + str(check_digit(trav))))
    assert r.disposition == "unverified" and r.findings[0].rule == "BV-RTN-SERIES"


def test_lookalike_severity_split() -> None:
    reg = from_csv(
        ["id,name,website", "n1,North Gable Bank,northgablebank.example", "n2,Elm Bank,elmbk.example"]
    )
    two_edits = verify(Claim(website="northgatebnk.example"), registry=reg)
    (f,) = [x for x in two_edits.findings if x.rule == "BV-DOMAIN-LOOKALIKE"]
    assert f.severity == "warn" and f.evidence["near"][0]["distance"] == 2
    folded = verify(Claim(website="northgab1ebnk.example"), registry=reg)
    (f,) = [x for x in folded.findings if x.rule == "BV-DOMAIN-LOOKALIKE"]
    assert f.severity == "high"
    bolted = verify(Claim(website="secure-northgablebank.example"), registry=reg)
    assert bolted.disposition == "likely_fake"
    middle = verify(Claim(website="abcnorthgablebankxyz.example"), registry=reg)
    assert "BV-DOMAIN-LOOKALIKE" not in {x.rule for x in middle.findings}
