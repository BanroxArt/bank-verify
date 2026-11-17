from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from bankverify import registry
from bankverify.registry import Registry, name_key


def test_csv_registry(reg: Registry) -> None:
    assert len(reg) == 6
    (inst,) = reg.by_domain("oakmeadowbank.example")
    assert inst.name == "Oakmeadow Bank" and inst.state == "IL"
    assert [i.id for i in reg.by_name("COBALT RIVER BANK NA")] == ["syn:12103"]
    assert reg.get("syn:12100") is inst
    with pytest.raises(ValueError):
        registry.from_csv(["id,name", "1,x"])


def test_name_key() -> None:
    assert name_key("The Oakmeadow Bank, N.A.") == "oakmeadow"
    assert name_key("First National Bank") == "first national bank"
    assert name_key("Harbor Point Savings Bank") == "harbor point"
    assert name_key("Prairie Ash Federal Credit Union") == name_key("prairie ash cu")


def _page(rows: list[dict[str, Any]], total: int) -> dict[str, Any]:
    return {
        "meta": {"total": total, "index": {"createTimestamp": "2026-11-13T12:55:01Z"}},
        "data": [{"data": r} for r in rows],
    }


ROWS = [
    {"NAME": f"Synthetic Bank {n}", "CERT": 90000 + n, "WEBADDR": f"www.synbank{n}.example", "CITY": "X"}
    | {"STALP": "KS", "ACTIVE": 1}
    for n in range(7)
]


def test_fetch_fdic_pages_until_total() -> None:
    calls: list[dict[str, list[str]]] = []

    def get(url: str) -> bytes:
        q = parse_qs(urlsplit(url).query)
        calls.append(q)
        off, lim = int(q["offset"][0]), int(q["limit"][0])
        return json.dumps(_page(ROWS[off : off + lim], len(ROWS))).encode()

    reg = registry.fetch_fdic(get, page_size=3)
    assert len(reg) == 7 and len(calls) == 3
    assert calls[0]["filters"] == ["ACTIVE:1"]
    assert reg.as_of == "2026-11-13T12:55:01Z"
    assert reg.by_domain("synbank4.example")[0].id == "fdic:90004"


def test_fetch_fdic_refuses_partial() -> None:
    def get(url: str) -> bytes:
        return json.dumps(_page(ROWS[:3], 7)).encode()

    with pytest.raises(RuntimeError):
        registry.fetch_fdic(get, page_size=3, max_pages=1)


def test_snapshot_round_trip_and_merge(tmp_path: Any, reg: Registry) -> None:
    fdic = registry.from_fdic_pages([_page(ROWS, 7), _page([ROWS[0] | {"ACTIVE": 0}], 1)])
    assert len(fdic) == 7
    p = tmp_path / "snap.json"
    p.write_text(json.dumps(fdic.to_json()))
    back = registry.load(p)
    assert back.as_of == fdic.as_of and len(back) == 7
    raw = tmp_path / "raw.json"
    raw.write_text(json.dumps(_page(ROWS[:2], 2)))
    assert len(registry.load(raw)) == 2
    both = Registry.merge([reg, back])
    assert len(both) == 13 and both.as_of == "2026-11-13T12:55:01Z"
