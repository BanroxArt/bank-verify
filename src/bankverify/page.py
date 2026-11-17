"""Facts from a saved copy of a web page. Never fetches anything.

Point it at HTML you already captured (a sandbox, your proxy, a URL scanner
export). Opening a live scam site from a bank workstation is how people get
phished; this module has no network code on purpose.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from . import aba

_SKIP = frozenset({"script", "style", "noscript", "template", "svg"})
_VOID = frozenset({"br", "hr", "img", "input", "meta", "link", "source", "wbr", "area", "base", "col"})
_BLOCK = frozenset(
    {"p", "div", "li", "td", "th", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "footer",
     "header", "nav", "article", "aside", "form", "label", "button", "option", "title", "address"}
)  # fmt: skip

_KEYPAD = {c: str(d) for d, cs in ((2, "abc"), (3, "def"), (4, "ghi"), (5, "jkl"), (6, "mno"),
                                    (7, "pqrs"), (8, "tuv"), (9, "wxyz")) for c in cs}  # fmt: skip

# North American numbers, digits or vanity capitals after the area code. Vanity
# numbers are printed in capitals; lower case would match street addresses.
PHONE = re.compile(
    r"(?<![\w])(?:\+?1[\s.-]?)?\(?([2-9]\d{2})\)?[\s.-]?([2-9A-Z][0-9A-Z]{2})[\s.-]?([0-9A-Z]{4,7})(?![\w])"
)
FDIC_CLAIM = re.compile(
    r"(?i)\b(member\s+fdic|fdic[\s-]+insured|insured\s+by\s+(the\s+)?fdic|fdic\s+insurance|"
    r"backed\s+by\s+the\s+full\s+faith\s+and\s+credit)\b"
)
NCUA_CLAIM = re.compile(r"(?i)\b(federally\s+insured\s+by\s+(the\s+)?ncua|ncua[\s-]+insured)\b")


def phone_digits(raw: str) -> str:
    """Ten-digit form; vanity letters go through the phone keypad."""
    s = "".join(_KEYPAD.get(c.lower(), c) for c in raw if c.isalnum())
    if len(s) == 11 and s.startswith("1"):
        s = s[1:]
    return s[:10] if len(s) >= 10 else s


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title: list[str] = []
        self.skip = 0
        self.in_title = False
        self.password_fields = 0
        self.forms: list[str] = []
        self.links: list[str] = []
        self.images_alt: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag in _SKIP:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "input" and a.get("type", "").lower() == "password":
            self.password_fields += 1
        elif tag == "form":
            self.forms.append(a.get("action", ""))
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "img" and a.get("alt"):
            self.images_alt.append(a["alt"])
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag in _SKIP:
            self.skip -= 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        if self.in_title:
            self.title.append(data)
        self.parts.append(data)


@dataclass
class PageFacts:
    title: str
    text: str
    password_fields: int
    form_actions: list[str]
    links: list[str]
    routing_numbers: list[str]
    phones: list[str]
    fdic_claims: list[str]
    ncua_claims: list[str]
    template_hash: int = 0
    tagline_hashes: list[str] = field(default_factory=list)


def visible_text(html: str) -> _Text:
    p = _Text()
    p.feed(html)
    p.close()
    return p


def _squash(s: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def extract(html: str, brand: str = "") -> PageFacts:
    p = visible_text(html)
    text = _squash("".join(p.parts) + "\n" + "\n".join(p.images_alt))
    phones = []
    for m in PHONE.finditer(text):
        raw = m.group(0)
        if sum(c.isalpha() for c in raw) > 7:
            continue  # words, not a vanity number
        d = phone_digits(raw)
        if len(d) == 10 and d not in phones:
            phones.append(d)
    return PageFacts(
        title=_squash("".join(p.title)),
        text=text,
        password_fields=p.password_fields,
        form_actions=p.forms,
        links=p.links,
        routing_numbers=aba.find_in_text(text),
        phones=phones,
        fdic_claims=sorted({m.group(0).lower() for m in FDIC_CLAIM.finditer(text)}),
        ncua_claims=sorted({m.group(0).lower() for m in NCUA_CLAIM.finditer(text)}),
        template_hash=simhash(mask_brand(text, brand)),
        tagline_hashes=sentence_hashes(mask_brand(text, brand)),
    )


def mask_brand(text: str, brand: str) -> str:
    """Replace the bank's own name so two copies of one kit look the same."""
    out = text
    if brand.strip():
        words = [re.escape(w) for w in brand.split() if w]
        if words:
            out = re.sub(r"(?i)\b" + r"\s+".join(words) + r"\b", " BRAND ", out)
    return out


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def simhash(text: str, shingle: int = 4) -> int:
    """64-bit SimHash over word shingles. Near-identical pages differ in a few bits."""
    words = _words(text)
    if len(words) < shingle:
        grams = [" ".join(words)] if words else []
    else:
        grams = [" ".join(words[i : i + shingle]) for i in range(len(words) - shingle + 1)]
    if not grams:
        return 0
    acc = [0] * 64
    for g in grams:
        h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big")
        for bit in range(64):
            acc[bit] += 1 if h >> bit & 1 else -1
    return sum(1 << bit for bit in range(64) if acc[bit] > 0)


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def sentence_hashes(text: str, min_words: int = 8) -> list[str]:
    """Short hashes of long sentences. Kits reuse marketing copy word for word."""
    out: list[str] = []
    for sent in re.split(r"(?<=[.!?])\s+|\n", text):
        w = _words(sent)
        if len(w) >= min_words:
            h = hashlib.sha256(" ".join(w).encode()).hexdigest()[:16]
            if h not in out:
                out.append(h)
    return out
