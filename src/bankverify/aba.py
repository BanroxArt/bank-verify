"""ABA routing transit numbers: structure, check digit and series.

The structure and the series table follow the ABA Routing Number Policy &
Procedures, section IV: XXXX YYYY C, where XXXX is the Federal Reserve routing
symbol, YYYY the ABA institution identifier and C the check digit. The check
digit makes 3*(d1+d4+d7) + 7*(d2+d5+d8) + (d3+d6+d9) a multiple of 10.

A number that passes every test here is only well formed. Whether anyone was
ever assigned it is a directory question (see ``fedach``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

WEIGHTS = (3, 7, 1, 3, 7, 1, 3, 7, 1)

SeriesKind = Literal[
    "government",
    "bank",
    "thrift_legacy",
    "electronic_id",
    "travelers_checks",
    "internal",
    "reserved",
]

# (low, high, kind, label) on the first two digits, from the ABA policy text.
_SERIES: tuple[tuple[int, int, SeriesKind, str], ...] = (
    (0, 0, "government", "checks and drafts of the U.S. Government and its agencies"),
    (1, 12, "bank", "banks, Federal Reserve Banks, FHLBs, Farm Credit and state government units"),
    (13, 20, "reserved", "reserved for future use"),
    (21, 32, "thrift_legacy", "thrift institutions; new assignment discontinued in 1985"),
    (33, 49, "reserved", "reserved for future use"),
    (50, 59, "internal", "internal process control at banks and Reserve Banks"),
    (60, 60, "reserved", "reserved for future use"),
    (61, 72, "electronic_id", "Electronic Transaction Identifiers"),
    (73, 79, "reserved", "reserved for future use"),
    (80, 80, "travelers_checks", "traveler's check identifiers; paper items only"),
    (81, 99, "reserved", "reserved for future use"),
)

# Nine digits not glued to other digits or letters. Separators inside the
# number (spaces, dashes) are not accepted: a routing number is never printed
# that way and allowing it pulls in phone numbers and dates.
_CANDIDATE = re.compile(r"(?<![\w-])(\d{9})(?![\w-])")


def check_digit(first8: str) -> int:
    """The ninth digit that makes ``first8`` a valid routing number."""
    if len(first8) != 8 or not first8.isdigit():
        raise ValueError("need exactly eight digits")
    total = sum(int(d) * w for d, w in zip(first8, WEIGHTS, strict=False))
    return (10 - total % 10) % 10


def checksum_ok(rtn: str) -> bool:
    if len(rtn) != 9 or not rtn.isdigit():
        return False
    return sum(int(d) * w for d, w in zip(rtn, WEIGHTS, strict=True)) % 10 == 0


def series(rtn: str) -> tuple[SeriesKind, str]:
    head = int(rtn[:2])
    for low, high, kind, label in _SERIES:
        if low <= head <= high:
            return kind, label
    raise AssertionError("series table covers 00-99")


@dataclass(frozen=True)
class RoutingCheck:
    raw: str
    rtn: str
    well_formed: bool
    checksum_ok: bool
    series_kind: SeriesKind | None
    series_label: str
    fed_district: int | None
    problems: tuple[str, ...] = field(default=())

    @property
    def plausible(self) -> bool:
        """Well formed, check digit right, and in a series that carries payments."""
        return (
            self.well_formed
            and self.checksum_ok
            and self.series_kind in ("bank", "thrift_legacy", "electronic_id", "government")
        )


def normalise(raw: str) -> str:
    return re.sub(r"[\s-]", "", raw.strip())


def check(raw: str) -> RoutingCheck:
    rtn = normalise(raw)
    problems: list[str] = []
    if len(rtn) != 9 or not rtn.isdigit():
        problems.append("not nine digits")
        return RoutingCheck(raw, rtn, False, False, None, "", None, tuple(problems))
    ok = checksum_ok(rtn)
    if not ok:
        problems.append(f"check digit should be {check_digit(rtn[:8])}, not {rtn[8]}")
    kind, label = series(rtn)
    if kind in ("reserved", "internal"):
        problems.append(f"series {rtn[:2]} is {label}")
    elif kind == "travelers_checks":
        problems.append("traveler's check identifiers cannot be used for wires or ACH")
    head = int(rtn[:2])
    district: int | None = None
    if 1 <= head <= 12:
        district = head
    elif 21 <= head <= 32:
        district = head - 20
    elif 61 <= head <= 72:
        district = head - 60
    return RoutingCheck(raw, rtn, True, ok, kind, label, district, tuple(problems))


def find_in_text(text: str) -> list[str]:
    """Nine-digit runs in free text whose check digit is right.

    Most nine-digit strings in a web page are not routing numbers. Keeping
    only those that pass the check digit drops about nine in ten of them;
    what is left still needs context, which the caller has.
    """
    seen: dict[str, None] = {}
    for m in _CANDIDATE.finditer(text):
        if checksum_ok(m.group(1)):
            seen.setdefault(m.group(1), None)
    return list(seen)
