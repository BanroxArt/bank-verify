from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from bankverify.domains import DomainIndex, damerau, host_of, label_ok, registrable, skeleton, unicode_host


def test_host_of() -> None:
    assert host_of("https://WWW.OakMeadowBank.example:8443/login?x=1") == "oakmeadowbank.example"
    assert host_of("oakmeadowbank.example/path") == "oakmeadowbank.example"
    assert host_of("  ") == ""
    assert host_of("http://") == ""
    assert host_of("https://b\u00fccher.example/") == "xn--bcher-kva.example"


def test_registrable() -> None:
    assert registrable("login.secure.bank.example") == "bank.example"
    assert registrable("ubn.live.loadingloading.com.ng") == "loadingloading.com.ng"
    assert registrable("bank.co.uk") == "bank.co.uk"
    assert registrable("example") == "example"


def test_skeleton_folds_tricks() -> None:
    assert skeleton("0akmeadowbank") == skeleton("oakmeadowbnk")
    assert skeleton("rnybank") == skeleton("mybank")
    cyr = "\u043eakmeadowbank"  # Cyrillic o
    assert skeleton(cyr) == skeleton("oakmeadowbank")
    assert skeleton("prairie-ash-federal-credit-union") == skeleton("prairieashcu")
    assert unicode_host("xn--bcher-kva.example") == "b\u00fccher.example"


words = st.text(alphabet="abcdefgh", max_size=12)


@given(words, words)
def test_damerau_symmetric_and_bounded(a: str, b: str) -> None:
    d1, d2 = damerau(a, b, 3), damerau(b, a, 3)
    assert d1 == d2
    assert 0 <= d1 <= 4
    assert (d1 == 0) == (a == b)


def test_damerau_values() -> None:
    assert damerau("bank", "bnak", 2) == 1
    assert damerau("kitten", "sitting", 5) == 3
    assert damerau("kitten", "sitting", 2) == 3


def index() -> DomainIndex:
    return DomainIndex(
        {
            "oakmeadowbank.example": ["a"],
            "cobaltriverbank.example": ["b"],
            "fnb.example": ["c"],
            "fnc.example": ["d"],
        }
    )


def test_lookalikes() -> None:
    idx = index()
    assert idx.lookalikes("oakmeadowbank.example") == []
    (x,) = idx.lookalikes("oakmeadowbank.test")
    assert x.how == "other_suffix"
    (x,) = idx.lookalikes("oakmeadowbnk.example")
    assert x.how == "confusable"
    (x,) = idx.lookalikes("cobaltrivrbank.example")
    assert (x.how, x.distance) == ("edit", 1)
    (x,) = idx.lookalikes("cobaltriverbanklogin.example")
    assert x.how == "contains"
    # three-letter bank labels have too many honest neighbours for edit distance
    assert idx.lookalikes("fnd.example") == []


def test_label_ok() -> None:
    assert label_ok("oak-bank")
    assert not label_ok("-oak")
    assert not label_ok("oak_bank")


@given(
    st.text(alphabet="abcdefg", min_size=2, max_size=12), st.text(alphabet="abcdefg", min_size=2, max_size=12)
)
def test_bigram_filter_never_drops_a_close_pair(a: str, b: str) -> None:
    from bankverify.domains import bigrams

    d = damerau(a, b, 2)
    if d <= 2:
        assert len(bigrams(b) - bigrams(a)) <= 3 * d
