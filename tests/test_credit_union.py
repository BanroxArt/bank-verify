"""Credit unions are not in FDIC BankFind. Missing from it must mean unverified, never fake."""

from __future__ import annotations

import pytest

from bankverify.fedach import RoutingDirectory
from bankverify.page import extract
from bankverify.registry import Institution, Registry, from_csv, name_kind
from bankverify.verify import Claim, verify

# Shaped like a BankFind snapshot: every row is FDIC-insured, so none is a credit union.
FDIC_ONLY = Registry(
    [
        Institution("fdic:1", "Prairie Ash Bank", "https://www.prairieashbank.example/", source="fdic"),
        Institution("fdic:2", "Lakeshore Community Bank", "lakeshorecommunity.example", source="fdic"),
        Institution("fdic:3", "Oakmeadow Bank", "oakmeadowbank.example", source="fdic"),
    ],
    label="fdic-bankfind",
)


def rules(
    claim: Claim, reg: Registry = FDIC_ONLY, directory: RoutingDirectory | None = None
) -> dict[str, str]:
    r = verify(claim, registry=reg, directory=directory)
    assert r.disposition != "likely_fake", [(f.rule, f.severity) for f in r.findings]
    return {f.rule: f.severity for f in r.findings}


def test_name_kinds() -> None:
    assert name_kind("Prairie Ash Federal Credit Union") == "credit_union"
    assert name_kind("Lakeshore FCU") == "credit_union"
    assert name_kind("Prairie Ash Bank, N.A.") == "bank"
    assert name_kind("Prairie Ash") == ""
    assert Institution("fdic:9", "Anything", source="fdic").kind == "bank"


def test_credit_union_name_is_not_an_fdic_bank() -> None:
    # Before: name keys matched "Prairie Ash Bank" and the claim came back consistent.
    r = verify(Claim(name="Prairie Ash Credit Union"), registry=FDIC_ONLY)
    assert r.disposition == "unverified"
    assert {f.rule for f in r.findings} == {"BV-NAME-UNLISTED", "BV-NCUA-CHECK"}
    (note,) = [f for f in r.findings if f.rule == "BV-NCUA-CHECK"]
    assert "NCUA" in note.message and note.evidence["ncua"].startswith("https://mapping.ncua.gov/")


@pytest.mark.parametrize(
    "claim",
    [
        Claim(name="Prairie Ash Credit Union", website="prairieashcu.example"),
        Claim(name="Lakeshore Community Credit Union", website="lakeshorecommunitycu.example"),
        Claim(name="Lakeshore Community FCU", website="lakeshorecommunityfcu.org"),
        Claim(website="lakeshorecommunitycu.org"),
        Claim(
            name="Lakeshore Community",
            website="lakeshore-community.org",
            page=extract("Federally insured by NCUA"),
        ),
        Claim(
            name="Quiet River Credit Union",
            website="quietrivercu.org",
            page=extract("<p>Federally insured by NCUA</p><form><input type=password></form>"),
        ),
    ],
    ids=["same-words-as-bank", "community-cu", "fcu-bolted-on", "domain-only", "ncua-page", "unknown-cu"],
)
def test_credit_union_missing_from_fdic_is_unverified(claim: Claim) -> None:
    got = rules(claim)
    assert got["BV-NCUA-CHECK"] == "warn"
    assert "BV-NAME-DOMAIN" not in got
    assert got.get("BV-DOMAIN-LOOKALIKE", "warn") == "warn"


def test_credit_union_routing_number(directory: RoutingDirectory) -> None:
    # The FedACH directory does list credit unions; a match there is fine with no FDIC entry.
    got = rules(Claim(name="Prairie Ash Credit Union", routing="291906612"), directory=directory)
    assert "BV-RTN-NAME" not in got and "BV-RTN-UNLISTED" not in got
    # A bank claiming a credit union's routing number is a real mismatch, not an FDIC miss.
    r = verify(Claim(name="Prairie Ash Bank", routing="291906612"), registry=FDIC_ONLY, directory=directory)
    assert r.disposition == "likely_fake" and "BV-RTN-NAME" in {f.rule for f in r.findings}


def test_loaded_credit_union_list_is_used() -> None:
    cu = from_csv(["id,name,website", "ncua:1,Prairie Ash Credit Union,prairieashcu.example"], label="cu.csv")
    reg = Registry.merge([FDIC_ONLY, cu])
    r = verify(Claim(name="Prairie Ash Credit Union", website="prairieashcu.example"), registry=reg)
    assert r.disposition == "consistent"
    assert [i.id for i in r.matched_institutions] == ["ncua:1"]
    # Not in either list: still unverified, still pointed at NCUA.
    got = rules(Claim(name="Quiet River Credit Union", website="quietrivercu.org"), reg=reg)
    assert got["BV-NCUA-CHECK"] == "warn"
    # A bank-looking claim with a credit union list loaded gets no NCUA note.
    r = verify(Claim(name="Nowhere Bank"), registry=reg)
    assert {f.rule for f in r.findings} == {"BV-NAME-UNLISTED"}


def test_fdic_claim_on_unlisted_domain_is_a_warning() -> None:
    # A bank's unreported product site is not fake just because BankFind lacks the domain.
    got = rules(Claim(name="Some Bank", website="somebank.example", page=extract("<p>Member FDIC</p>")))
    assert got["BV-FDIC-CLAIM"] == "warn"


def test_bank_impersonation_still_high() -> None:
    r = verify(Claim(name="Oakmeadow Bank", website="oakmeadowbnk.example"), registry=FDIC_ONLY)
    assert r.disposition == "likely_fake"
