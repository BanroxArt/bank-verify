from __future__ import annotations

from bankverify.page import extract, hamming, mask_brand, phone_digits, sentence_hashes, simhash

from .conftest import page


def test_kit_page_facts() -> None:
    f = extract(page("harborline-trust.html"), "Harborline Trust")
    assert f.title == "Harborline Trust | Online Banking"
    assert f.password_fields == 1 and f.form_actions == ["/auth.php"]
    assert f.routing_numbers == ["251480576"]
    assert f.phones == [phone_digits("1-800-BANKING")]
    assert f.fdic_claims == ["member fdic"]
    assert "var t" not in f.text and ".hero" not in f.text


def test_phone_digits() -> None:
    assert phone_digits("1-800-BANKING") == "800" + "2265464"
    assert phone_digits("(555) 555-0110") == "5555550110"
    assert phone_digits("+1 555 555 0111") == "5555550111"


def test_street_addresses_are_not_phones() -> None:
    f = extract("<p>Visit 800 Main Street or 212 Lakeview Drive.</p><p>Call 555-555-0112.</p>")
    assert f.phones == ["5555550112"]


def test_ncua_claim() -> None:
    f = extract("<footer>Federally insured by NCUA</footer>")
    assert f.ncua_claims == ["federally insured by ncua"] and f.fdic_claims == []


def test_brand_mask_makes_kit_copies_identical() -> None:
    a = extract(page("harborline-trust.html"), "Harborline Trust")
    b = extract(page("meridian-crest-bank.html"), "Meridian Crest Bank")
    c = extract(page("oakmeadow-bank.html"), "Oakmeadow Bank")
    assert hamming(a.template_hash, b.template_hash) == 0
    assert hamming(a.template_hash, c.template_hash) > 12
    assert set(a.tagline_hashes) == set(b.tagline_hashes)
    assert mask_brand("Welcome to Meridian  Crest Bank", "Meridian Crest Bank") == "Welcome to  BRAND "
    assert mask_brand("x", " ") == "x"


def test_simhash_edges() -> None:
    assert simhash("") == 0
    assert simhash("two words") == simhash("Two, words!")
    assert sentence_hashes("short one. " * 3) == []


def test_unrelated_pages_are_far_apart() -> None:
    a = simhash("checking savings certificates wire transfers mobile deposit branch hours " * 5)
    b = simhash("auto loans mortgage refinance home equity student lending rates today " * 5)
    assert hamming(a, b) > 12
