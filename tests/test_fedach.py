from __future__ import annotations

import datetime as dt

import pytest

from bankverify.fedach import DirectoryError, RoutingDirectory, parse_fedach_line, read_csv

from .conftest import EX


def test_fixed_width_fields(directory: RoutingDirectory) -> None:
    (rec,) = directory.lookup("071903181")
    assert rec.name == "OAKMEADOW BANK"
    assert (rec.city, rec.state, rec.office, rec.record_type) == ("SPRINGFIELD", "IL", "O", "1")
    assert rec.changed == dt.date(2026, 3, 15)
    assert rec.phone == "5555550110"
    assert not rec.renumbered


def test_renumbered_chain(directory: RoutingDirectory) -> None:
    assert directory.resolve("042204505") == ["042204505", "042204411"]
    assert directory.resolve("042204411") == ["042204411"]
    assert directory.resolve("000000000") == ["000000000"]


def test_bad_lines() -> None:
    with pytest.raises(DirectoryError):
        parse_fedach_line("071903181O short")
    with pytest.raises(DirectoryError):
        parse_fedach_line("ABCDEFGHI" + " " * 146)


def test_two_digit_years() -> None:
    line = (EX / "fedach-synthetic.txt").read_text().splitlines()[0]
    old = line[:20] + "123199" + line[26:]
    assert parse_fedach_line(old).changed == dt.date(1999, 12, 31)
    blank = line[:20] + "000000" + line[26:]
    assert parse_fedach_line(blank).changed is None


def test_csv_directory() -> None:
    rows = ["routing,name,city,state,phone", "71903181,Oakmeadow Bank,Springfield,IL,(555) 555-0110"]
    (rec,) = list(read_csv(rows))
    assert rec.routing == "071903181" and rec.phone == "5555550110"
    with pytest.raises(DirectoryError):
        list(read_csv(["rtn,bank", "1,2"]))
    with pytest.raises(DirectoryError):
        list(read_csv(["routing,name", "12AB,x"]))
