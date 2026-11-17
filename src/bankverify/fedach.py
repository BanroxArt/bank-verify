"""Routing directories you already hold: the FedACH participant file, or a CSV.

The full E-Payments Routing Directory comes from the Federal Reserve Banks to
FedLine customers, under terms that forbid selling, relicensing or using it
for commercial gain. This module only reads a copy you obtained yourself; the
package ships no directory data.

FedACH fixed-width layout (155 characters per record), 1-based positions:

    1-9 routing number        10 office code (O main, B branch)
    11-19 servicing FRB       20 record type (0 FRB, 1 use this RTN, 2 use new RTN)
    21-26 change date MMDDYY  27-35 new routing number
    36-71 customer name       72-107 address    108-127 city
    128-129 state             130-134 ZIP       135-138 ZIP+4
    139-141 area code         142-144 prefix    145-148 suffix
    149 institution status    150 data view     151-155 filler
"""

from __future__ import annotations

import csv
import datetime as dt
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

RECORD_LEN = 155


class DirectoryError(ValueError):
    pass


@dataclass(frozen=True)
class RoutingRecord:
    routing: str
    name: str
    city: str = ""
    state: str = ""
    phone: str = ""
    office: str = ""
    record_type: str = ""
    new_routing: str = ""
    changed: dt.date | None = None
    source: str = "csv"

    @property
    def renumbered(self) -> bool:
        return self.record_type == "2" and self.new_routing.strip("0") != ""


def _date_mmddyy(s: str) -> dt.date | None:
    s = s.strip()
    if not s or s == "000000":
        return None
    try:
        month, day, yy = int(s[0:2]), int(s[2:4]), int(s[4:6])
        # Two-digit years: the directory has no records from before 1970.
        year = 1900 + yy if yy >= 70 else 2000 + yy
        return dt.date(year, month, day)
    except ValueError:
        return None


def parse_fedach_line(line: str, lineno: int = 0) -> RoutingRecord:
    line = line.rstrip("\r\n")
    if len(line) < 150:
        raise DirectoryError(f"line {lineno}: {len(line)} characters, expected {RECORD_LEN}")
    line = line.ljust(RECORD_LEN)
    rtn = line[0:9]
    if not rtn.isdigit():
        raise DirectoryError(f"line {lineno}: routing number field is not numeric")
    phone = (line[138:141] + line[141:144] + line[144:148]).strip()
    return RoutingRecord(
        routing=rtn,
        office=line[9],
        record_type=line[19],
        changed=_date_mmddyy(line[20:26]),
        new_routing=line[26:35].strip(),
        name=line[35:71].strip(),
        city=line[107:127].strip(),
        state=line[127:129].strip(),
        phone=phone if phone.strip("0") else "",
        source="fedach",
    )


def read_fedach(lines: Iterable[str]) -> Iterator[RoutingRecord]:
    for n, line in enumerate(lines, 1):
        if line.strip():
            yield parse_fedach_line(line, n)


def read_csv(lines: Iterable[str]) -> Iterator[RoutingRecord]:
    """CSV with a header; needs ``routing`` and ``name``, may have city, state, phone."""
    reader = csv.DictReader(lines)
    fields = {f.strip().lower() for f in reader.fieldnames or ()}
    if not {"routing", "name"} <= fields:
        raise DirectoryError("CSV directory needs routing and name columns")
    for row in reader:
        r = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        rtn = r["routing"].zfill(9)
        if not (len(rtn) == 9 and rtn.isdigit()):
            raise DirectoryError(f"CSV row {reader.line_num}: bad routing number")
        yield RoutingRecord(
            routing=rtn,
            name=r["name"],
            city=r.get("city", ""),
            state=r.get("state", ""),
            phone="".join(c for c in r.get("phone", "") if c.isdigit()),
            source="csv",
        )


class RoutingDirectory:
    def __init__(self, records: Iterable[RoutingRecord], label: str = "") -> None:
        self.label = label
        self._by_rtn: dict[str, list[RoutingRecord]] = {}
        for rec in records:
            self._by_rtn.setdefault(rec.routing, []).append(rec)

    def __len__(self) -> int:
        return len(self._by_rtn)

    def lookup(self, rtn: str) -> list[RoutingRecord]:
        """Records for ``rtn``, main office first."""
        recs = self._by_rtn.get(rtn, [])
        return sorted(recs, key=lambda r: (r.office != "O", r.name))

    def resolve(self, rtn: str, max_hops: int = 5) -> list[str]:
        """Follow renumbering (record type 2) to the routing number in use now."""
        chain = [rtn]
        while len(chain) <= max_hops:
            recs = self.lookup(chain[-1])
            nxt = next((r.new_routing for r in recs if r.renumbered), "")
            if not nxt or nxt in chain:
                break
            chain.append(nxt)
        return chain

    @classmethod
    def load(cls, path: Path) -> RoutingDirectory:
        text = path.read_text(encoding="latin-1")
        lines = text.splitlines()
        first = next((ln for ln in lines if ln.strip()), "")
        if path.suffix.lower() == ".csv" or "," in first[:40]:
            return cls(read_csv(lines), label=path.name)
        return cls(read_fedach(lines), label=path.name)
