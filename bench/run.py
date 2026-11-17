"""Look-alike recall, false positives and speed.

    PYTHONPATH=src python bench/run.py [fdic-snapshot.json]

Without a snapshot it builds a synthetic registry of 4,000 banks. With one
(``bankverify fetch-fdic --out fdic.json``) it uses the real FDIC list, which
is how the numbers in docs/benchmarks.md were made. Typo-squats are generated
from registry domains; negatives are random two-word business names that are
not on file.
"""

from __future__ import annotations

import random
import sys
import time
from pathlib import Path

from bankverify import registry
from bankverify.cluster import Sighting, cluster
from bankverify.domains import split_registrable
from bankverify.page import PageFacts
from bankverify.registry import Institution, Registry
from bankverify.verify import Claim, verify

rng = random.Random(20261117)
WORDS = [
    "oak",
    "river",
    "stone",
    "harbor",
    "cedar",
    "lake",
    "prairie",
    "summit",
    "valley",
    "granite",
    "maple",
    "pine",
    "bay",
    "ridge",
    "meadow",
    "county",
    "city",
    "farmers",
    "citizens",
    "peoples",
    "union",
    "home",
    "heritage",
    "pioneer",
    "liberty",
]
BIZ = [
    "bakery",
    "plumbing",
    "dental",
    "garden",
    "studio",
    "coffee",
    "motors",
    "roofing",
    "books",
    "yoga",
    "pets",
    "design",
    "travel",
    "tailor",
    "florist",
    "kitchen",
    "fitness",
    "cleaning",
    "lighting",
    "printing",
]


def synthetic_registry(n: int) -> Registry:
    out = []
    for i in range(n):
        name = " ".join(rng.sample(WORDS, 2)).title() + rng.choice([" Bank", " State Bank", " Savings Bank"])
        label = name.lower().replace(" ", "") + (str(i) if rng.random() < 0.3 else "")
        out.append(Institution(f"syn:{i}", name, f"https://www.{label}.example/"))
    return Registry(out, label="synthetic")


def mutate(label: str) -> str:
    kind = rng.randrange(6)
    if kind == 0 and "bank" in label:
        return label.replace("bank", "bnk")
    if kind == 1 and "o" in label:
        return label.replace("o", "0", 1)
    if kind == 2 and len(label) > 8:
        i = rng.randrange(1, len(label) - 1)
        return label[:i] + label[i + 1 :]
    if kind == 3 and len(label) > 8:
        i = rng.randrange(1, len(label) - 2)
        return label[:i] + label[i + 1] + label[i] + label[i + 2 :]
    if kind == 4:
        return label + rng.choice(["-login", "online", "-secure"])
    return label.replace("l", "1", 1) if "l" in label else label + "s"


def main() -> None:
    reg = registry.load(Path(sys.argv[1])) if len(sys.argv) > 1 else synthetic_registry(4000)
    domains = [d for d in reg.domains.owners if len(split_registrable(d)[0]) >= 8]
    sample = rng.sample(domains, min(1000, len(domains)))
    t0 = time.perf_counter()
    found = high = 0
    for d in sample:
        label, suffix = split_registrable(d)
        fake = f"{mutate(label)}.{suffix}"
        if fake in reg.domains:
            continue
        r = verify(Claim(website=fake), registry=reg)
        f = [x for x in r.findings if x.rule == "BV-DOMAIN-LOOKALIKE"]
        found += bool(f)
        high += bool(f and f[0].severity == "high")
    dt_pos = time.perf_counter() - t0
    fp = fp_high = 0
    for _ in range(1000):
        fake = f"{rng.choice(WORDS)}{rng.choice(BIZ)}{rng.randrange(100)}.example"
        r = verify(Claim(website=fake), registry=reg)
        f = [x for x in r.findings if x.rule == "BV-DOMAIN-LOOKALIKE"]
        fp += bool(f)
        fp_high += bool(f and f[0].severity == "high")
    print(f"registry: {reg.label}, {len(reg.domains.owners)} domains")
    print(
        f"typo-squats: {found}/{len(sample)} flagged, {high} high; {dt_pos / len(sample) * 1000:.2f} ms/claim"
    )
    print(f"business names not on file: {fp}/1000 flagged as look-alikes, {fp_high} high")

    items = []
    for i in range(20000):
        g = i % 500
        facts = PageFacts("", "", 0, [], [], [f"{g:09d}"], [], [], [], template_hash=rng.getrandbits(64))
        items.append(Sighting(str(i), facts=facts))
    t0 = time.perf_counter()
    groups = cluster(items)
    print(f"cluster: 20,000 sightings in {time.perf_counter() - t0:.2f} s, {len(groups)} groups")


if __name__ == "__main__":
    main()
