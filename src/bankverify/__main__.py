"""Command line: bankverify routing | check | batch | scan | cluster | fetch-fdic | kits."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import __version__, aba, kits, rdap, registry
from .cluster import Sighting, cluster
from .domains import host_of, registrable
from .fedach import RoutingDirectory
from .page import extract
from .verify import Claim, Report, verify

EXIT = {"consistent": 0, "unverified": 3, "likely_fake": 2, "invalid": 2}


def https_get(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("only https URLs are fetched")
    req = urllib.request.Request(url, headers={"User-Agent": f"bank-verify/{__version__}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body: bytes = resp.read()
        return body


def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def _sources(a: argparse.Namespace) -> dict[str, Any]:
    regs = [registry.load(Path(p)) for p in a.registry or []]
    return {
        "registry": registry.Registry.merge(regs) if regs else None,
        "directory": RoutingDirectory.load(Path(a.directory)) if a.directory else None,
        "kits": [] if a.no_kits else kits.load(Path(a.kits) if a.kits else None),
        "today": a.today,
    }


def _registered(a: argparse.Namespace, website: str, given: dt.date | None) -> dt.date | None:
    if given or not a.rdap or not website:
        return given
    host = host_of(website)
    return rdap.lookup(registrable(host), https_get) if host else None


def _print_report(r: Report) -> None:
    head = f"{r.claim_id + ': ' if r.claim_id else ''}{r.disposition.upper()}"
    print(head)
    for f in r.findings:
        print(f"  [{f.severity:4}] {f.rule}: {f.message}")
    for i in r.matched_institutions[:5]:
        print(f"  on file: {i.id} {i.name} ({i.city}, {i.state}) {i.website}")
    for rec in r.routing_records[:3]:
        print(f"  directory: {rec.routing} {rec.name} {rec.city} {rec.state}")
    if r.registry_as_of:
        print(f"  registry as of {r.registry_as_of}")


def cmd_routing(a: argparse.Namespace) -> int:
    rc = aba.check(a.number)
    out: dict[str, Any] = {
        "routing": rc.rtn,
        "well_formed": rc.well_formed,
        "checksum_ok": rc.checksum_ok,
        "series": rc.series_kind,
        "series_label": rc.series_label,
        "fed_district": rc.fed_district,
        "problems": list(rc.problems),
        "assigned": None,
        "note": "well formed only; load a directory to see whether it is assigned",
    }
    if a.directory and rc.well_formed:
        d = RoutingDirectory.load(Path(a.directory))
        out["directory"] = [{"name": r.name, "city": r.city, "state": r.state} for r in d.lookup(rc.rtn)]
        out["resolves_to"] = d.resolve(rc.rtn)[-1]
        out["assigned"] = bool(out["directory"])
        out["note"] = f"looked up in {d.label}"
    print(json.dumps(out, indent=2))
    return 0 if rc.plausible else 2


def cmd_check(a: argparse.Namespace) -> int:
    src = _sources(a)
    facts = extract(Path(a.page).read_text(encoding="utf-8", errors="replace"), a.name) if a.page else None
    claim = Claim(
        name=a.name,
        routing=a.routing,
        website=a.website,
        phone=a.phone,
        registered=_registered(a, a.website, a.registered),
        page=facts,
    )
    r = verify(claim, **src)
    if a.json:
        print(json.dumps(r.to_json(), indent=2, default=str))
    else:
        _print_report(r)
    return EXIT[r.disposition]


def _jsonl(path: Path) -> Iterator[dict[str, Any]]:
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{n}: {e.msg}") from e


def cmd_batch(a: argparse.Namespace) -> int:
    src = _sources(a)
    base = Path(a.claims).parent
    counts: dict[str, int] = {}
    worst = 0
    for row in _jsonl(Path(a.claims)):
        page = row.get("html_file")
        facts = (
            extract((base / page).read_text(encoding="utf-8", errors="replace"), row.get("name", ""))
            if page
            else None
        )
        reg = _date(row["registered"]) if row.get("registered") else None
        claim = Claim(
            id=str(row.get("id", "")),
            name=row.get("name", ""),
            routing=str(row.get("routing", "")),
            website=row.get("website", ""),
            phone=row.get("phone", ""),
            registered=_registered(a, row.get("website", ""), reg),
            page=facts,
        )
        r = verify(claim, **src)
        counts[r.disposition] = counts.get(r.disposition, 0) + 1
        worst = max(worst, EXIT[r.disposition] if r.disposition != "unverified" else 0)
        print(json.dumps(r.to_json(), default=str))
    print(json.dumps({"summary": counts}), file=sys.stderr)
    return worst


def cmd_scan(a: argparse.Namespace) -> int:
    facts = extract(Path(a.page).read_text(encoding="utf-8", errors="replace"), a.brand)
    hits = kits.match(kits.load(Path(a.kits) if a.kits else None), facts=facts, domain=a.website)
    out = {
        "title": facts.title,
        "password_fields": facts.password_fields,
        "routing_numbers": facts.routing_numbers,
        "phones": facts.phones,
        "fdic_claims": facts.fdic_claims,
        "ncua_claims": facts.ncua_claims,
        "template_hash": f"{facts.template_hash:016x}",
        "kits": [{"id": h.kit.id, "confidence": h.confidence, "matched": h.matched} for h in hits],
    }
    print(json.dumps(out, indent=2))
    return 2 if hits else 0


def cmd_cluster(a: argparse.Namespace) -> int:
    base = Path(a.sightings).parent
    items = []
    for row in _jsonl(Path(a.sightings)):
        page = row.get("html_file")
        facts = (
            extract((base / page).read_text(encoding="utf-8", errors="replace"), row.get("brand", ""))
            if page
            else None
        )
        items.append(
            Sighting(
                id=str(row["id"]),
                seen=row.get("seen", ""),
                domain=row.get("domain", ""),
                brand=row.get("brand", ""),
                routing=str(row.get("routing", "")),
                phone=row.get("phone", ""),
                facts=facts,
            )
        )
    ignore = [tuple(x.split(":", 1)) for x in a.ignore or []]
    groups = cluster(
        items,
        template_bits=a.template_bits,
        ignore=[(k, v) for k, v in ignore],
        min_size=a.min_size,
    )
    print(json.dumps([g.to_json() for g in groups], indent=2))
    return 0


def cmd_fetch_fdic(a: argparse.Namespace) -> int:
    reg = registry.fetch_fdic(https_get)
    Path(a.out).write_text(json.dumps(reg.to_json(), indent=1) + "\n", encoding="utf-8")
    print(f"{len(reg)} active institutions, index {reg.as_of}, written to {a.out}")
    return 0


def cmd_kits(a: argparse.Namespace) -> int:
    for k in kits.load(Path(a.kits) if a.kits else None):
        print(f"{k.id}  {k.title}")
        if k.first_seen or k.last_seen:
            print(f"    first detections {k.first_seen} to {k.last_seen}")
        for s in k.sources:
            print(f"    {s.get('publisher', '')}, {s.get('date', '')}: {s['url']}")
    return 0


def _add_sources(p: argparse.ArgumentParser) -> None:
    p.add_argument("--registry", action="append", help="FDIC snapshot JSON or registry CSV (repeatable)")
    p.add_argument("--directory", help="FedACH directory file or routing CSV you hold")
    p.add_argument("--kits", help="kit signatures TOML (default: the bundled list)")
    p.add_argument("--no-kits", action="store_true")
    p.add_argument("--rdap", action="store_true", help="look up domain registration dates over RDAP")
    p.add_argument("--today", type=_date, default=None, help="as-of date for domain age (YYYY-MM-DD)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bankverify", description=__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("routing", help="check a routing number")
    p.add_argument("number")
    p.add_argument("--directory")
    p.set_defaults(fn=cmd_routing)

    p = sub.add_parser("check", help="check one claimed bank identity")
    p.add_argument("--name", default="")
    p.add_argument("--routing", default="")
    p.add_argument("--website", default="")
    p.add_argument("--phone", default="")
    p.add_argument("--page", help="saved HTML of the site (never fetched)")
    p.add_argument("--registered", type=_date, default=None, help="domain creation date")
    p.add_argument("--json", action="store_true")
    _add_sources(p)
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("batch", help="check claims from a JSONL file")
    p.add_argument("claims")
    _add_sources(p)
    p.set_defaults(fn=cmd_batch)

    p = sub.add_parser("scan", help="facts and kit matches from a saved page")
    p.add_argument("page")
    p.add_argument("--brand", default="")
    p.add_argument("--website", default="")
    p.add_argument("--kits")
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("cluster", help="group sightings by shared artifacts")
    p.add_argument("sightings")
    p.add_argument("--template-bits", type=int, default=6)
    p.add_argument("--ignore", action="append", help="kind:value to leave out, e.g. phone:5550100000")
    p.add_argument("--min-size", type=int, default=2)
    p.set_defaults(fn=cmd_cluster)

    p = sub.add_parser("fetch-fdic", help="snapshot active FDIC institutions from BankFind (read-only)")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_fetch_fdic)

    p = sub.add_parser("kits", help="list known kits and their sources")
    p.add_argument("--kits")
    p.set_defaults(fn=cmd_kits)

    a = ap.parse_args(argv)
    try:
        rc: int = a.fn(a)
    except (ValueError, OSError, KeyError, rdap.RdapError) as e:
        print(f"bankverify: {e}", file=sys.stderr)
        return 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
