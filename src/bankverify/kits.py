"""Known fake-bank kits and matching a page or a claim against them."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from .domains import host_of, registrable
from .page import PageFacts, phone_digits

STRONG = ("taglines", "strings", "routing_numbers", "phones", "domains")


def _norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


@dataclass(frozen=True)
class Kit:
    id: str
    title: str
    first_seen: str
    last_seen: str
    summary: str
    sources: tuple[dict[str, str], ...]
    taglines: tuple[str, ...] = ()
    strings: tuple[str, ...] = ()
    routing_numbers: tuple[str, ...] = ()
    phones: tuple[str, ...] = ()
    tlds: tuple[str, ...] = ()
    domains: tuple[str, ...] = ()


@dataclass
class KitHit:
    kit: Kit
    matched: dict[str, list[str]] = field(default_factory=dict)

    @property
    def strong_kinds(self) -> list[str]:
        return [k for k in STRONG if self.matched.get(k)]

    @property
    def confidence(self) -> str:
        n = len(self.strong_kinds)
        return "high" if n >= 2 else "medium" if n == 1 else "low"


def _kit(d: dict[str, Any]) -> Kit:
    ind = d.get("indicators", {})
    return Kit(
        id=d["id"],
        title=d["title"],
        first_seen=d.get("first_seen", ""),
        last_seen=d.get("last_seen", ""),
        summary=" ".join(d.get("summary", "").split()),
        sources=tuple(d.get("sources", ())),
        **{k: tuple(str(x) for x in ind.get(k, ())) for k in (*STRONG, "tlds")},
    )


def load(path: Path | None = None) -> list[Kit]:
    if path is None:
        raw = resources.files("bankverify").joinpath("data/kits.toml").read_text(encoding="utf-8")
    else:
        raw = path.read_text(encoding="utf-8")
    data = tomllib.loads(raw)
    kits = [_kit(k) for k in data.get("kit", [])]
    for k in kits:
        if not k.sources:
            raise ValueError(f"kit {k.id}: every kit needs a public source")
    return kits


def match(
    kits: list[Kit],
    *,
    facts: PageFacts | None = None,
    domain: str = "",
    routing: str = "",
    phone: str = "",
) -> list[KitHit]:
    host = host_of(domain) if domain else ""
    reg = registrable(host) if host else ""
    text_n = _norm(facts.text) if facts else ""
    routings = set(facts.routing_numbers if facts else ()) | ({routing} if routing else set())
    phones = set(facts.phones if facts else ()) | ({phone_digits(phone)} if phone else set())
    hits: list[KitHit] = []
    for kit in kits:
        hit = KitHit(kit)
        if text_n:
            hit.matched["taglines"] = [t for t in kit.taglines if _norm(t) and _norm(t) in text_n]
            hit.matched["strings"] = [s for s in kit.strings if _norm(s) and _norm(s) in text_n]
        hit.matched["routing_numbers"] = sorted(routings & set(kit.routing_numbers))
        hit.matched["phones"] = sorted(p for p in kit.phones if phone_digits(p) in phones)
        if host:
            hit.matched["domains"] = [
                d for d in kit.domains if host == d or host.endswith("." + d) or reg == d
            ]
            tld = host.rsplit(".", 1)[-1]
            hit.matched["tlds"] = [tld] if tld in kit.tlds else []
        hit.matched = {k: v for k, v in hit.matched.items() if v}
        if hit.strong_kinds:
            hits.append(hit)
    return hits
