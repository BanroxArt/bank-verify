from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from bankverify import aba

eight = st.text(alphabet="0123456789", min_size=8, max_size=8)


@given(eight)
def test_computed_check_digit_always_validates(first8: str) -> None:
    assert aba.checksum_ok(first8 + str(aba.check_digit(first8)))


@given(eight, st.integers(0, 8), st.integers(1, 9))
def test_any_single_digit_change_is_caught(first8: str, pos: int, delta: int) -> None:
    good = first8 + str(aba.check_digit(first8))
    bad = good[:pos] + str((int(good[pos]) + delta) % 10) + good[pos + 1 :]
    assert not aba.checksum_ok(bad)


def test_series_table_covers_every_prefix() -> None:
    for head in range(100):
        kind, label = aba.series(f"{head:02d}0000000")
        assert kind and label


def test_kit_numbers_from_the_report() -> None:
    real_looking = aba.check("251480576")
    assert real_looking.checksum_ok and real_looking.series_kind == "thrift_legacy"
    assert real_looking.fed_district == 5 and real_looking.plausible
    variant = aba.check("981480576")
    assert not variant.checksum_ok and variant.series_kind == "reserved" and not variant.plausible
    assert "check digit should be 4" in variant.problems[0]


def test_format_and_special_series() -> None:
    assert not aba.check("12345").well_formed
    assert aba.check("0719-0318 1").rtn == "071903181"
    tc = aba.check("80" + "000000" + "0")
    assert tc.series_kind == "travelers_checks"
    eti = "610000" + "00"
    assert aba.check(eti + str(aba.check_digit(eti))).fed_district == 1


def test_check_digit_input() -> None:
    import pytest

    with pytest.raises(ValueError):
        aba.check_digit("1234567")


def test_find_in_text_keeps_only_valid_numbers() -> None:
    text = "ABA 071903181, acct 123456789, ref 071903181, order 251480576x, id 2514805760"
    assert aba.find_in_text(text) == ["071903181"]
