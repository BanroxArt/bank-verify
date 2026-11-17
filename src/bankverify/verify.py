"""Check one claimed bank identity and say what lines up and what does not.

A claim is whatever someone handed you: a bank name on a statement, a
routing number in wire instructions, a website in a text message, a support
number, a saved copy of the page. Every input is optional; each finding says
which inputs it used.

Dispositions, worst first:

- ``invalid``: the routing number cannot exist (format, check digit, series).
- ``likely_fake``: at least one high finding, for example a known kit, a
  look-alike of a listed bank's domain, or an FDIC claim on an unlisted site.
- ``unverified``: nothing ties the claim to a listed institution, but nothing
  points at a known fake either.
- ``consistent``: the inputs you gave agree with the registries you loaded.

A name or website that is simply not in the FDIC list is never ``likely_fake``
on that ground alone: credit unions, foreign banks, trust companies and
fintech apps are not in BankFind. Those come back ``unverified``, with a note
to check NCUA's list when the claim could be a credit union.

``consistent`` is not "safe". Impostors use real banks' names, numbers and
phone numbers all the time; this checks the identity, not the person.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from . import aba
from .domains import LookAlike, host_of, registrable
from .fedach import RoutingDirectory, RoutingRecord
from .kits import Kit, KitHit, match
from .page import PageFacts, phone_digits
from .registry import (
    Institution,
    Registry,
    kinds_compatible,
    label_is_credit_union,
    name_key,
    name_kind,
    name_tokens,
)

Severity = Literal["high", "warn", "info"]
Disposition = Literal["invalid", "likely_fake", "unverified", "consistent"]

# Shown with BV-TLD only; on its own a TLD proves nothing.
CHEAP_TLDS_SOURCE = "netskope-2026-11-16"
NCUA_LOCATOR = "https://mapping.ncua.gov/ResearchCreditUnion"


@dataclass
class Claim:
    name: str = ""
    routing: str = ""
    website: str = ""
    phone: str = ""
    registered: dt.date | None = None  # domain creation date, from RDAP or WHOIS
    page: PageFacts | None = None
    id: str = ""


@dataclass
class Finding:
    rule: str
    severity: Severity
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class Report:
    claim_id: str
    disposition: Disposition
    findings: list[Finding]
    matched_institutions: list[Institution]
    routing_records: list[RoutingRecord]
    kit_hits: list[KitHit]
    registry_as_of: str = ""
    directory: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "disposition": self.disposition,
            "findings": [asdict(f) for f in self.findings],
            "matched_institutions": [asdict(i) for i in self.matched_institutions],
            "routing_records": [
                {**asdict(r), "changed": r.changed.isoformat() if r.changed else None}
                for r in self.routing_records
            ],
            "kits": [
                {"id": h.kit.id, "confidence": h.confidence, "matched": h.matched} for h in self.kit_hits
            ],
            "registry_as_of": self.registry_as_of,
            "directory": self.directory,
        }


def _name_close(claimed: str, listed: str) -> bool:
    """Directory names are abbreviated to 36 characters; compare distinctive words.

    A credit union and a bank never match, however alike the rest of the name.
    """
    if not kinds_compatible(name_kind(claimed), name_kind(listed)):
        return False
    a = set(name_key(claimed).split())
    b = set(name_key(listed).split())
    if not a or not b:
        a, b = set(name_tokens(claimed)), set(name_tokens(listed))
    if a & b:
        return True
    # "OAKMONT FIN BK" against "Oakmont": prefix match on the first word.
    fa, fb = name_key(claimed)[:5], name_key(listed)[:5]
    return len(fa) >= 4 and fa == fb


def _routing_findings(
    claim: Claim, directory: RoutingDirectory | None, out: list[Finding]
) -> list[RoutingRecord]:
    rc = aba.check(claim.routing)
    if not rc.well_formed:
        out.append(Finding("BV-RTN-FORMAT", "high", "routing number is not nine digits", {"raw": rc.raw}))
        return []
    if not rc.checksum_ok:
        out.append(
            Finding(
                "BV-RTN-CHECKSUM",
                "high",
                f"check digit is wrong ({rc.problems[0]}); no bank has this routing number",
                {"routing": rc.rtn},
            )
        )
    if rc.series_kind in ("reserved", "internal"):
        out.append(
            Finding(
                "BV-RTN-SERIES",
                "high",
                f"series {rc.rtn[:2]} is {rc.series_label}; it is never assigned to a bank account",
                {"routing": rc.rtn, "series": rc.rtn[:2]},
            )
        )
    elif rc.series_kind == "travelers_checks":
        out.append(Finding("BV-RTN-SERIES", "warn", rc.problems[-1], {"routing": rc.rtn}))
    elif rc.series_kind == "thrift_legacy":
        out.append(
            Finding(
                "BV-RTN-SERIES",
                "info",
                f"series {rc.rtn[:2]} is a thrift series; ABA has assigned no new numbers in it since "
                "1985, so an institution chartered later should have a 01-12 number",
                {"routing": rc.rtn, "series": rc.rtn[:2]},
            )
        )
    if directory is None or not rc.checksum_ok:
        return []
    recs = directory.lookup(rc.rtn)
    if not recs:
        out.append(
            Finding(
                "BV-RTN-UNLISTED",
                "high",
                f"routing number is not in the directory you loaded ({directory.label})",
                {"routing": rc.rtn},
            )
        )
        return []
    chain = directory.resolve(rc.rtn)
    if len(chain) > 1:
        out.append(
            Finding(
                "BV-RTN-RENUMBERED",
                "info",
                f"directory says send items to {chain[-1]} instead",
                {"chain": chain},
            )
        )
    if claim.name and not any(_name_close(claim.name, r.name) for r in recs):
        out.append(
            Finding(
                "BV-RTN-NAME",
                "high",
                f"routing number belongs to {recs[0].name!r}, not {claim.name!r}",
                {"routing": rc.rtn, "listed_name": recs[0].name, "claimed_name": claim.name},
            )
        )
    if claim.phone and all(r.phone for r in recs):
        want = phone_digits(claim.phone)
        if want not in {r.phone for r in recs}:
            out.append(
                Finding(
                    "BV-RTN-PHONE",
                    "info",
                    "phone differs from the directory contact (that number is for payment operations, "
                    "so a different customer line is normal)",
                    {"claimed": want, "listed": sorted({r.phone for r in recs})},
                )
            )
    return recs


def _claims_credit_union(claim: Claim, reg: str = "") -> bool:
    return (
        name_kind(claim.name) == "credit_union"
        or (bool(reg) and label_is_credit_union(reg.split(".")[0]))
        or bool(claim.page and claim.page.ncua_claims)
    )


def _ncua_note(claim: Claim, registry: Registry, out: list[Finding], reg: str = "") -> None:
    """Not in the list is not fake: say where a credit union would be listed."""
    cu = _claims_credit_union(claim, reg)
    if registry.has_credit_unions and not cu:
        return
    if cu and registry.has_credit_unions:
        msg = (
            "this reads as a credit union and is not in the credit union list you loaded either; check "
            "NCUA's credit union locator for a current entry before treating it as fake"
        )
    elif cu:
        msg = (
            "this reads as a credit union; credit unions are insured by NCUA and are not in FDIC BankFind, "
            "so not finding it there says nothing. Check NCUA's credit union locator"
        )
    else:
        msg = (
            f"{registry.label or 'the registry'} has no credit unions in it; if this is a credit union, "
            "check NCUA's credit union locator before treating it as fake"
        )
    out.append(Finding("BV-NCUA-CHECK", "warn", msg, {"ncua": NCUA_LOCATOR}))


def _site_findings(
    claim: Claim, registry: Registry | None, out: list[Finding], now: dt.date
) -> list[Institution]:
    host = host_of(claim.website)
    if not host:
        out.append(
            Finding("BV-DOMAIN-FORMAT", "warn", "website is not a usable host", {"raw": claim.website})
        )
        return []
    reg = registrable(host)
    tld = host.rsplit(".", 1)[-1]
    if tld in {"sbs", "cc", "pro", "live", "online", "info"}:
        out.append(
            Finding(
                "BV-TLD",
                "info",
                f".{tld} is one of the low-cost TLDs used by the fake-bank kit in the cited report; "
                "plenty of honest sites use it too",
                {"tld": tld, "source": CHEAP_TLDS_SOURCE},
            )
        )
    if claim.registered is not None:
        age = (now - claim.registered).days
        if age < 90:
            out.append(
                Finding(
                    "BV-DOMAIN-AGE",
                    "high" if age < 30 else "warn",
                    f"domain registered {age} days ago; a bank's main site is almost never that new",
                    {"registered": claim.registered.isoformat(), "age_days": age},
                )
            )
    if registry is None:
        return []
    owners = registry.by_domain(reg)
    if owners:
        if claim.name and not any(_name_close(claim.name, i.name) for i in owners):
            out.append(
                Finding(
                    "BV-DOMAIN-NAME",
                    "warn",
                    f"{reg} is on file for {owners[0].name!r}, not {claim.name!r}",
                    {"domain": reg, "listed": [i.id for i in owners]},
                )
            )
        return owners
    looks: list[LookAlike] = registry.domains.lookalikes(reg)
    if looks:
        listed = [registry.by_domain(x.listed) for x in looks]
        # Same letters under a trick, or one edit on a long name: someone meant to
        # be mistaken for that bank. Two edits on a short name is often just
        # another bank with a similar name, so it is a warning.
        strong = any(
            x.how in ("confusable", "other_suffix", "contains") or (x.distance == 1 and len(x.listed) >= 12)
            for x in looks
        )
        # A credit union's own site next to a bank's (lakeshorecommunitycu.org beside
        # lakeshorecommunity.com) is two institutions with one place name, not a trick.
        cu_beside_banks = _claims_credit_union(claim, reg) and all(
            i.kind == "bank" for owners_ in listed for i in owners_
        )
        out.append(
            Finding(
                "BV-DOMAIN-LOOKALIKE",
                "high" if strong and not cu_beside_banks else "warn",
                f"{reg} is not on file but looks like {looks[0].listed} "
                f"({', '.join(i.name for i in listed[0][:2])})"
                + (
                    "; that is a bank, and a credit union with a similar name is not in FDIC data"
                    if cu_beside_banks
                    else ""
                ),
                {
                    "domain": reg,
                    "near": [{"domain": x.listed, "how": x.how, "distance": x.distance} for x in looks[:5]],
                },
            )
        )
    named = registry.by_name(claim.name) if claim.name else []
    if named and _claims_credit_union(claim, reg):
        named = [i for i in named if i.kind != "bank"]
    if named:
        sites = sorted({i.domain for i in named if i.domain})
        out.append(
            Finding(
                "BV-NAME-DOMAIN",
                "high" if sites else "warn",
                f"{claim.name!r} matches {len(named)} listed institution(s), but none has {reg} on file"
                + (f" (on file: {', '.join(sites[:3])})" if sites else ""),
                {"domain": reg, "listed": [i.id for i in named[:10]], "sites_on_file": sites[:10]},
            )
        )
    elif not looks:
        out.append(
            Finding(
                "BV-DOMAIN-UNLISTED",
                "warn",
                f"{reg} is not on file for any institution in {registry.label or 'the registry'}",
                {"domain": reg},
            )
        )
        if claim.name:
            out.append(
                Finding(
                    "BV-NAME-UNLISTED",
                    "warn",
                    f"no listed institution is called {claim.name!r}",
                    {"name_key": name_key(claim.name)},
                )
            )
    if not named:
        _ncua_note(claim, registry, out, reg)
    if claim.page is not None:
        if claim.page.fdic_claims:
            # A warning, not high: banks run product sites on domains they never reported,
            # so a miss in the FDIC list cannot make a page fake by itself.
            out.append(
                Finding(
                    "BV-FDIC-CLAIM",
                    "warn",
                    "page claims FDIC insurance, but the domain is not on file for any insured bank; "
                    "confirm with the bank on the number in its FDIC listing (12 CFR 328.102 prohibits "
                    "misrepresenting insured status)",
                    {"phrases": claim.page.fdic_claims, "domain": reg},
                )
            )
        if claim.page.password_fields:
            out.append(
                Finding(
                    "BV-LOGIN-UNLISTED",
                    "warn",
                    "page asks for a password on a domain not on file for any listed institution",
                    {"password_fields": claim.page.password_fields},
                )
            )
    return named


def _page_routing(claim: Claim, out: list[Finding]) -> None:
    if claim.page is None or not claim.routing:
        return
    others = [r for r in claim.page.routing_numbers if r != aba.normalise(claim.routing)]
    if others:
        out.append(
            Finding(
                "BV-PAGE-RTN",
                "info",
                "page shows routing number(s) other than the one claimed",
                {"page": others},
            )
        )


def _disposition(findings: list[Finding]) -> Disposition:
    rules_high = {f.rule for f in findings if f.severity == "high"}
    if rules_high & {"BV-RTN-FORMAT", "BV-RTN-CHECKSUM", "BV-RTN-SERIES"}:
        return "invalid"
    if rules_high:
        return "likely_fake"
    if any(f.severity == "warn" for f in findings):
        return "unverified"
    return "consistent"


def verify(
    claim: Claim,
    *,
    registry: Registry | None = None,
    directory: RoutingDirectory | None = None,
    kits: list[Kit] | None = None,
    today: dt.date | None = None,
) -> Report:
    now = today or dt.datetime.now(dt.UTC).date()
    findings: list[Finding] = []
    records: list[RoutingRecord] = []
    insts: list[Institution] = []
    if claim.page is None and claim.routing == "" and claim.website == "" and claim.name == "":
        raise ValueError("nothing to check: give a name, routing number, website or page")
    if claim.routing:
        records = _routing_findings(claim, directory, findings)
    if claim.website:
        insts = _site_findings(claim, registry, findings, now)
    elif claim.name and registry is not None:
        insts = registry.by_name(claim.name)
        if not insts:
            findings.append(
                Finding("BV-NAME-UNLISTED", "warn", f"no listed institution is called {claim.name!r}", {})
            )
            _ncua_note(claim, registry, findings)
    _page_routing(claim, findings)
    hits = match(
        kits or [],
        facts=claim.page,
        domain=claim.website,
        routing=aba.normalise(claim.routing) if claim.routing else "",
        phone=claim.phone,
    )
    for h in hits:
        findings.append(
            Finding(
                "BV-KIT",
                "high",
                f"matches known fake-bank kit {h.kit.id} on {', '.join(h.strong_kinds)}",
                {"kit": h.kit.id, "matched": h.matched, "source": h.kit.sources[0]["url"]},
            )
        )
    if not findings and registry is None and directory is None and not kits:
        findings.append(
            Finding(
                "BV-NO-SOURCES", "warn", "no registry, directory or kit list loaded; nothing was compared", {}
            )
        )
    order = {"high": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (order[f.severity], f.rule))
    return Report(
        claim_id=claim.id,
        disposition=_disposition(findings),
        findings=findings,
        matched_institutions=insts,
        routing_records=records,
        kit_hits=hits,
        registry_as_of=registry.as_of if registry else "",
        directory=directory.label if directory else "",
    )
