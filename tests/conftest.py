from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from bankverify import kits, registry
from bankverify.fedach import RoutingDirectory

EX = Path(__file__).resolve().parents[1] / "examples"
TODAY = dt.date(2026, 11, 17)


@pytest.fixture(scope="session")
def reg() -> registry.Registry:
    return registry.load(EX / "registry.csv")


@pytest.fixture(scope="session")
def directory() -> RoutingDirectory:
    return RoutingDirectory.load(EX / "fedach-synthetic.txt")


@pytest.fixture(scope="session")
def bundled_kits() -> list[kits.Kit]:
    return kits.load()


def page(name: str) -> str:
    return (EX / "pages" / name).read_text(encoding="utf-8")
