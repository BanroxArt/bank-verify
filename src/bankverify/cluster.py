"""Group sightings of fake banks by what the operators reuse.

Netskope's write-up of the kit tied to 29 fake-bank domains lists the
template, tagline, routing number and support number as common artifacts
across deployments (pages captured from six domains shared them), and calls
the shared artifacts "the most durable link between deployments". Domains
come and go; link sightings on the artifacts, not on the bank name.

Input is one JSON object per line:

    {"id": "s1", "seen": "2026-10-27", "domain": "...", "brand": "...",
     "routing": "...", "phone": "...", "html_file": "pages/s1.html"}

Every field except ``id`` is optional. With ``html_file`` the page is read
from disk (never fetched) and its routing numbers, phones, long sentences and
template hash are added.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import aba
from .domains import host_of, registrable
from .page import PageFacts, hamming, phone_digits

BANDS = 8
BAND_BITS = 64 // BANDS


@dataclass
class Sighting:
    id: str
    seen: str = ""
    domain: str = ""
    brand: str = ""
    routing: str = ""
    phone: str = ""
    facts: PageFacts | None = None

    def artifacts(self) -> set[tuple[str, str]]:
        out: set[tuple[str, str]] = set()
        if self.routing:
            out.add(("routing", aba.normalise(self.routing)))
        if self.phone:
            out.add(("phone", phone_digits(self.phone)))
        if self.facts:
            out |= {("routing", r) for r in self.facts.routing_numbers}
            out |= {("phone", p) for p in self.facts.phones}
            out |= {("sentence", h) for h in self.facts.tagline_hashes}
        return out


class _DSU:
    def __init__(self, n: int) -> None:
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


@dataclass
class Cluster:
    members: list[Sighting]
    links: dict[str, list[str]] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        seen = sorted(s.seen for s in self.members if s.seen)
        return {
            "size": len(self.members),
            "brands": sorted({s.brand for s in self.members if s.brand}),
            "domains": sorted(
                {registrable(host_of(s.domain)) for s in self.members if s.domain and host_of(s.domain)}
            ),
            "first_seen": seen[0] if seen else "",
            "last_seen": seen[-1] if seen else "",
            "links": self.links,
            "members": [s.id for s in self.members],
        }


def cluster(
    sightings: Iterable[Sighting],
    *,
    template_bits: int = 6,
    ignore: Iterable[tuple[str, str]] = (),
    min_size: int = 2,
) -> list[Cluster]:
    """Connected groups of sightings that share an artifact or a near-identical template.

    Two pages count as one template when their 64-bit SimHashes differ in at
    most ``template_bits`` bits. With eight 8-bit bands, two hashes within
    seven bits must agree exactly on at least one band (pigeonhole), so only
    pages sharing a band are compared. For two unrelated pages the chance of
    landing within six bits is about 5e-12.

    ``ignore`` drops artifacts that would link everything, for example the
    routing number of a real bank that scam pages copy as decoration.
    """
    items = list(sightings)
    if template_bits >= BANDS:
        raise ValueError(f"template_bits must be below {BANDS} for the banding to be exact")
    skip = set(ignore)
    dsu = _DSU(len(items))
    by_art: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, s in enumerate(items):
        for art in s.artifacts() - skip:
            by_art[art].append(i)
    for idx in by_art.values():
        for j in idx[1:]:
            dsu.union(idx[0], j)
    template_links: list[tuple[int, int, int]] = []
    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, s in enumerate(items):
        if s.facts and s.facts.template_hash:
            h = s.facts.template_hash
            for b in range(BANDS):
                buckets[(b, h >> (b * BAND_BITS) & ((1 << BAND_BITS) - 1))].append(i)
    done: set[tuple[int, int]] = set()
    for idx in buckets.values():
        for a_pos, a in enumerate(idx):
            for b in idx[a_pos + 1 :]:
                if (a, b) in done:
                    continue
                done.add((a, b))
                fa, fb = items[a].facts, items[b].facts
                assert fa is not None and fb is not None
                d = hamming(fa.template_hash, fb.template_hash)
                if d <= template_bits:
                    dsu.union(a, b)
                    template_links.append((a, b, d))
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(items)):
        groups[dsu.find(i)].append(i)
    out: list[Cluster] = []
    for root, idx in groups.items():
        if len(idx) < min_size:
            continue
        members = set(idx)
        links: dict[str, list[str]] = {}
        for (kind, value), who in by_art.items():
            inside = [i for i in who if i in members]
            if len(inside) >= 2:
                links.setdefault(kind, []).append(f"{value} ({len(inside)})")
        tl = sorted(
            f"{items[a].id}~{items[b].id} ({d} bits)" for a, b, d in template_links if dsu.find(a) == root
        )
        if tl:
            links["template"] = tl
        out.append(Cluster([items[i] for i in sorted(idx)], {k: sorted(v) for k, v in links.items()}))
    out.sort(key=lambda c: (-len(c.members), c.members[0].id))
    return out
