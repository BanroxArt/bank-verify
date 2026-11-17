from __future__ import annotations

import json
from pathlib import Path

import pytest

from bankverify import __main__ as cli

from .conftest import EX

SRC = ["--registry", str(EX / "registry.csv"), "--directory", str(EX / "fedach-synthetic.txt")]


def test_routing(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["routing", "981480576"]) == 2
    assert json.loads(capsys.readouterr().out)["series"] == "reserved"
    assert cli.main(["routing", "042204505", "--directory", str(EX / "fedach-synthetic.txt")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["assigned"] is True and out["resolves_to"] == "042204411"


def test_check_text_and_json(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["check", "--name", "Harborline Trust", "--website", "harborlinetrust.example"]
    args += ["--page", str(EX / "pages" / "harborline-trust.html"), *SRC]
    assert cli.main(args) == 2
    out = capsys.readouterr().out
    assert out.startswith("LIKELY_FAKE") and "BV-KIT" in out
    assert cli.main(["check", "--name", "Oakmeadow Bank", "--routing", "071903181", "--json", *SRC]) == 0
    j = json.loads(capsys.readouterr().out)
    assert j["disposition"] == "consistent" and j["routing_records"][0]["name"] == "OAKMEADOW BANK"
    assert cli.main(["check", "--name", "Nowhere Bank", "--no-kits", *SRC]) == 3


def test_batch(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["batch", str(EX / "claims.jsonl"), "--today", "2026-11-17", *SRC]) == 2
    cap = capsys.readouterr()
    rows = [json.loads(x) for x in cap.out.splitlines()]
    assert [r["claim_id"] for r in rows][:2] == ["c1-real", "c2-kit"]
    assert json.loads(cap.err)["summary"]["likely_fake"] == 3


def test_scan_cluster_kits(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["scan", str(EX / "pages" / "oakmeadow-bank.html")]) == 0
    assert json.loads(capsys.readouterr().out)["routing_numbers"] == ["071903181"]
    assert cli.main(["cluster", str(EX / "sightings.jsonl")]) == 0
    assert json.loads(capsys.readouterr().out)[0]["members"] == ["s1", "s2", "s3"]
    assert cli.main(["kits"]) == 0
    assert "netskope" in capsys.readouterr().out


def test_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id": 1, "name": "x"}\nnot json\n')
    assert cli.main(["batch", str(bad), "--no-kits"]) == 1
    assert "bad.jsonl:2" in capsys.readouterr().err
    assert cli.main(["check", "--name", "x", "--registry", str(tmp_path / "missing.csv")]) == 1


def test_fetch_fdic_uses_https_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        cli.https_get("http://api.fdic.gov/")
    page = {"meta": {"total": 1, "index": {"createTimestamp": "2026-11-13T12:55:01Z"}},
            "data": [{"data": {"NAME": "Synthetic Bank", "CERT": 1, "WEBADDR": "synbank.example",
                               "ACTIVE": 1}}]}  # fmt: skip
    monkeypatch.setattr(cli, "https_get", lambda url: json.dumps(page).encode())
    out = tmp_path / "fdic.json"
    assert cli.main(["fetch-fdic", "--out", str(out)]) == 0
    assert json.loads(out.read_text())["institutions"][0]["id"] == "fdic:1"


def test_rdap_flag(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    import datetime as dt

    monkeypatch.setattr(cli.rdap, "lookup", lambda d, get: dt.date(2026, 11, 15))
    args = ["check", "--website", "oakmeadowbank.example", "--rdap", "--today", "2026-11-17", *SRC]
    assert cli.main(args) == 2
    assert "BV-DOMAIN-AGE" in capsys.readouterr().out
