"""Institutions on file with a regulator: names and the web addresses they report.

Sources this reads:

- FDIC BankFind Suite institutions API (``api.fdic.gov/banks/institutions``):
  NAME, CERT, WEBADDR, CITY, STALP, ACTIVE. Public, no key. ``fetch_fdic``
  pages through it read-only and writes a dated snapshot.
- Any CSV with ``id``, ``name`` and ``website`` columns (and optionally
  ``city``, ``state``, ``source``), for credit unions, trust companies or
  foreign banks you keep yourself.

A website on file means the regulator was told the bank uses that address.
It does not mean every page on that domain is safe, and a domain missing from
the file is not proof of fraud: credit unions, non-bank fintech apps, foreign
banks and state trust companies are not in the FDIC data.

Credit unions are insured by NCUA, not the FDIC, so BankFind never lists
them. A name that says "credit union" is never matched to an FDIC bank with
the same distinctive words: "Prairie Ash Credit Union" is not "Prairie Ash
Bank".
"""

from __future__ import annotations

import csv
import datetime as dt
import itertools
import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from .domains import DomainIndex, host_of, registrable

FDIC_API = "https://api.fdic.gov/banks/institutions"
FDIC_FIELDS = ("NAME", "CERT", "WEBADDR", "CITY", "STALP", "ACTIVE")


@dataclass(frozen=True)
class Institution:
    id: str
    name: str
    website: str = ""
    city: str = ""
    state: str = ""
    source: str = ""

    @property
    def domain(self) -> str:
        h = host_of(self.website)
        return registrable(h) if h else ""

    @property
    def kind(self) -> Kind:
        # Everything in FDIC BankFind is FDIC-insured, so none of it is a credit union.
        if self.source == "fdic":
            return "bank"
        return name_kind(self.name)


# Words that say what kind of institution it is rather than which one.
_GENERIC = frozenset(
    {
        "the", "of", "and", "bank", "banking", "banc", "bancorp", "na", "n", "a", "national",
        "association", "fsb", "ssb", "trust", "company", "co", "inc", "corp", "corporation",
        "savings", "loan", "federal", "credit", "union", "fcu", "cu", "state", "financial",
        "community", "first", "private", "capital", "reserve", "group", "holdings", "ltd",
        "limited", "plc", "digital", "global", "international", "online",
    }
)  # fmt: skip


def name_tokens(name: str) -> tuple[str, ...]:
    s = unicodedata.normalize("NFKD", name.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ")
    return tuple(t for t in re.split(r"[^a-z0-9]+", s) if t)


_CU_TOKENS = frozenset({"fcu", "cu"})
_BANK_TOKENS = frozenset(
    {"bank", "banking", "banc", "bancorp", "bk", "bnk", "savings", "fsb", "ssb", "trust", "national", "natl"}
)

Kind = str  # "credit_union", "bank" (any non-credit-union depository or trust), or "" (cannot tell)


def name_kind(name: str) -> Kind:
    """What kind of institution a name says it is, from its words alone."""
    toks = name_tokens(name)
    if _CU_TOKENS & set(toks) or any(a == "credit" and b == "union" for a, b in itertools.pairwise(toks)):
        return "credit_union"
    if _BANK_TOKENS & set(toks):
        return "bank"
    return ""


def label_is_credit_union(label: str) -> bool:
    """A domain label that reads as a credit union's: ``prairieashcu``, ``lakeshorefcu``."""
    label = label.lower().replace("-", "")
    return "creditunion" in label or label.endswith("cu")


def kinds_compatible(a: Kind, b: Kind) -> bool:
    return not (a and b and a != b)


def name_key(name: str) -> str:
    """Distinctive words of a name, in order: "The Oakmont Bank, N.A." gives "oakmont"."""
    toks = name_tokens(name)
    core = [t for t in toks if t not in _GENERIC]
    return " ".join(core) if core else " ".join(toks)


@dataclass
class Registry:
    institutions: list[Institution]
    as_of: str = ""
    label: str = ""

    def __post_init__(self) -> None:
        owners: dict[str, list[str]] = {}
        self._by_id = {i.id: i for i in self.institutions}
        self._by_key: dict[str, list[Institution]] = {}
        for inst in self.institutions:
            if inst.domain:
                owners.setdefault(inst.domain, []).append(inst.id)
            self._by_key.setdefault(name_key(inst.name), []).append(inst)
        self.domains = DomainIndex(owners)

    def __len__(self) -> int:
        return len(self.institutions)

    def get(self, inst_id: str) -> Institution | None:
        return self._by_id.get(inst_id)

    def by_domain(self, reg: str) -> list[Institution]:
        return [self._by_id[i] for i in self.domains.owners.get(reg, [])]

    def by_name(self, name: str) -> list[Institution]:
        """Institutions with the same distinctive words and a compatible kind."""
        want = name_kind(name)
        return [i for i in self._by_key.get(name_key(name), []) if kinds_compatible(want, i.kind)]

    @property
    def has_credit_unions(self) -> bool:
        return any(i.kind == "credit_union" for i in self.institutions)

    def to_json(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "as_of": self.as_of,
            "institutions": [asdict(i) for i in self.institutions],
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Registry:
        insts = [Institution(**{k: str(v) for k, v in d.items()}) for d in data["institutions"]]
        return cls(insts, as_of=str(data.get("as_of", "")), label=str(data.get("label", "")))

    @classmethod
    def merge(cls, regs: Iterable[Registry]) -> Registry:
        regs = list(regs)
        insts = [i for r in regs for i in r.institutions]
        dates = sorted(r.as_of for r in regs if r.as_of)
        return cls(insts, as_of=dates[0] if dates else "", label="+".join(r.label for r in regs))


def load(path: Path) -> Registry:
    if path.suffix.lower() == ".csv":
        return from_csv(path.read_text(encoding="utf-8").splitlines(), label=path.name)
    data = json.loads(path.read_text(encoding="utf-8"))
    if "institutions" in data:
        return Registry.from_json(data)
    return from_fdic_pages([data], label=path.name)


def from_csv(lines: Iterable[str], label: str = "csv") -> Registry:
    reader = csv.DictReader(lines)
    need = {"id", "name", "website"}
    have = {f.strip().lower() for f in reader.fieldnames or ()}
    if not need <= have:
        raise ValueError(f"registry CSV needs columns {sorted(need)}")
    out = []
    for row in reader:
        r = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        out.append(
            Institution(
                id=r["id"],
                name=r["name"],
                website=r["website"],
                city=r.get("city", ""),
                state=r.get("state", ""),
                source=r.get("source", label),
            )
        )
    return Registry(out, label=label)


def from_fdic_pages(pages: Iterable[dict[str, Any]], label: str = "fdic") -> Registry:
    out: list[Institution] = []
    as_of = ""
    for page in pages:
        idx = page.get("meta", {}).get("index", {})
        as_of = as_of or str(idx.get("createTimestamp", ""))
        for row in page.get("data", []):
            d = row.get("data", row)
            if str(d.get("ACTIVE", "1")) not in ("1", "True", "true"):
                continue
            out.append(
                Institution(
                    id=f"fdic:{d['CERT']}",
                    name=str(d.get("NAME", "")),
                    website=str(d.get("WEBADDR") or ""),
                    city=str(d.get("CITY") or ""),
                    state=str(d.get("STALP") or ""),
                    source="fdic",
                )
            )
    return Registry(out, as_of=as_of, label=label)


Fetch = Callable[[str], bytes]


def fetch_fdic(get: Fetch, page_size: int = 5000, max_pages: int = 20) -> Registry:
    """Active FDIC-insured institutions, paged read-only from BankFind.

    ``get`` takes a URL and returns the body; the CLI passes a plain HTTPS GET.
    """
    pages: list[dict[str, Any]] = []
    offset = 0
    total = None
    for _ in range(max_pages):
        q = urlencode(
            {
                "filters": "ACTIVE:1",
                "fields": ",".join(FDIC_FIELDS),
                "limit": str(page_size),
                "offset": str(offset),
                "sort_by": "CERT",
                "sort_order": "ASC",
            }
        )
        page = json.loads(get(f"{FDIC_API}?{q}"))
        pages.append(page)
        total = int(page.get("meta", {}).get("total", 0))
        offset += len(page.get("data", []))
        if not page.get("data") or offset >= total:
            break
    reg = from_fdic_pages(pages, label="fdic-bankfind")
    if total is not None and len(reg) < total:
        raise RuntimeError(f"FDIC returned {len(reg)} of {total} institutions; raise max_pages")
    if not reg.as_of:
        reg.as_of = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    return reg
