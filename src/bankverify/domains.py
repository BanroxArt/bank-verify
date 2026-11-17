"""Hostnames: normalising, the registrable part, and look-alike checks.

The registrable domain is taken with a short built-in list of multi-label
public suffixes (co.uk, com.ng and the like). That is enough for comparing a
claimed bank site with the address a regulator has on file; it is not a full
Public Suffix List, and the README says so.
"""

from __future__ import annotations

import contextlib
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

# Multi-label suffixes seen in bank and scam domains. Anything not listed is
# treated as a one-label suffix.
MULTI_SUFFIXES = frozenset(
    {
        "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.nz",
        "com.ng", "com.br", "com.mx", "com.ar", "com.co", "com.sg", "com.hk", "com.my",
        "com.ph", "com.tr", "com.cn", "co.za", "co.in", "co.jp", "co.kr", "com.pk",
        "com.vn", "com.ua", "com.gh", "co.ke", "com.eg", "com.sa", "ae.org", "us.com",
    }
)  # fmt: skip

# Characters people and scam kits use in place of others. Folded before
# comparing, so "rnybank" and "mybank", "0akbank" and "oakbank" meet.
_CONFUSABLE_SEQ = (("rn", "m"), ("vv", "w"), ("cl", "d"))
_CONFUSABLE_CHR = str.maketrans(
    {
        "0": "o", "1": "l", "3": "e", "5": "s", "7": "t", "8": "b", "9": "g",
        # Cyrillic and Greek letters that render like Latin ones.
        "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
        "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0458": "j", "\u03bf": "o",
        "\u03b1": "a", "\u03c1": "p", "\u0391": "a", "\u039f": "o",
    }
)  # fmt: skip

# Bank words and the short forms kits use for them. Folded to one spelling so
# that "oakmontfb" and "oakmontfinancialbank" are compared on what differs.
_BANK_WORDS = (
    ("federalcreditunion", "fcu"),
    ("creditunion", "cu"),
    ("financial", "fin"),
    ("national", "natl"),
    ("savings", "sav"),
    ("bank", "bk"),
    ("bnk", "bk"),
    ("fcu", "cu"),
)

_LABEL_OK = re.compile(r"^[a-z0-9-]{1,63}$")


def host_of(url_or_host: str) -> str:
    """Lower-case ASCII host from a URL, a bare host, or a host with a path."""
    s = url_or_host.strip()
    if not s:
        return ""
    if "://" not in s:
        s = "http://" + s
    host = (urlsplit(s).hostname or "").rstrip(".")
    if not host:
        return ""
    with contextlib.suppress(UnicodeError):
        host = host.encode("idna").decode("ascii") if not host.isascii() else host
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def unicode_host(host: str) -> str:
    """Punycode labels decoded, so confusable folding can see the letters."""
    out = []
    for label in host.split("."):
        if label.startswith("xn--"):
            try:
                out.append(label.encode("ascii").decode("idna"))
                continue
            except UnicodeError:
                pass
        out.append(label)
    return ".".join(out)


def registrable(host: str) -> str:
    """The part someone registers: ``bank.example.co.uk`` gives ``example.co.uk``."""
    labels = [x for x in host.split(".") if x]
    if len(labels) <= 2:
        return ".".join(labels)
    if ".".join(labels[-2:]) in MULTI_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def split_registrable(reg: str) -> tuple[str, str]:
    """``("oakmontbank", "com")`` from ``oakmontbank.com``."""
    label, _, suffix = reg.partition(".")
    return label, suffix


def plain(label: str) -> str:
    """Lower case, accents and hyphens gone, single look-alike characters folded."""
    s = unicodedata.normalize("NFKD", label.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.translate(_CONFUSABLE_CHR).replace("-", "")


def skeleton(label: str) -> str:
    """``plain`` plus bank-word abbreviations and multi-letter look-alikes."""
    s = plain(label)
    for word, short in _BANK_WORDS:
        s = s.replace(word, short)
    # Last, the folds that would break the bank words above ("credit" has an i).
    s = s.replace("i", "l")
    for a, b in _CONFUSABLE_SEQ:
        s = s.replace(a, b)
    return s


def bigrams(s: str) -> frozenset[str]:
    return frozenset(s[i : i + 2] for i in range(len(s) - 1))


def damerau(a: str, b: str, limit: int) -> int:
    """Optimal string alignment distance, or ``limit + 1`` once it is exceeded."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    if a == b:
        return 0
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, prev2[j - 2] + 1)
            cur[j] = v
            best = min(best, v)
        if best > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1] if prev[-1] <= limit else limit + 1


@dataclass(frozen=True)
class LookAlike:
    claimed: str
    listed: str
    how: str
    distance: int


# Words scam domains bolt onto a real bank's name.
BOLT_ONS = frozenset(
    {"login", "logon", "signin", "secure", "online", "verify", "support", "help", "update", "account",
     "accounts", "app", "web", "my", "bk", "auth", "portal", "service", "alert", "alerts"}
)  # fmt: skip


def _bolted(longer: str, shorter: str) -> bool:
    if longer.startswith(shorter):
        rest = longer[len(shorter) :]
    elif longer.endswith(shorter):
        rest = longer[: -len(shorter)]
    else:
        return False
    return len(shorter) >= 8 or rest in BOLT_ONS


class DomainIndex:
    """Registrable domains on file, indexed for look-alike tests.

    Each label is kept in two forms: ``plain`` (character look-alikes only)
    and ``skeleton`` (also bank-word abbreviations and rn/vv/cl). Folding
    helps with "bnk" for "bank" but hurts when the typo sits inside a folded
    word ("natlonal" no longer folds to "natl"), so every test takes the
    better of the two forms.
    """

    def __init__(self, domains: dict[str, list[str]]) -> None:
        # domains: registrable domain -> ids of the institutions using it
        self.owners = domains
        self._exact: dict[str, set[str]] = {}
        self._by_len: dict[int, list[tuple[str, str, frozenset[str]]]] = {}
        for reg in domains:
            label, _ = split_registrable(reg)
            u = unicode_host(label)
            for form in {plain(u), skeleton(u)}:
                self._exact.setdefault(form, set()).add(reg)
                self._by_len.setdefault(len(form), []).append((form, reg, bigrams(form)))

    def __contains__(self, reg: str) -> bool:
        return reg in self.owners

    def lookalikes(self, reg: str, max_edits: int | None = None, min_len: int = 6) -> list[LookAlike]:
        """Listed domains that a person could mistake for ``reg``.

        Three tests, cheapest first: the same label or folded form as a
        listed one (under any suffix), a listed name with a word bolted on the
        front or back, and a small edit distance. Short labels are skipped for
        the edit test because every four-letter bank has a dozen neighbours
        one edit away, and by default one edit is allowed under ten
        characters and two from ten up.
        """
        if reg in self.owners:
            return []
        label, suffix = split_registrable(reg)
        u = unicode_host(label)
        forms = {plain(u), skeleton(u)}
        out: dict[str, LookAlike] = {}
        for form in forms:
            for listed in self._exact.get(form, ()):
                l_label, l_suffix = split_registrable(listed)
                how = "other_suffix" if l_label == label and l_suffix != suffix else "confusable"
                out[listed] = LookAlike(reg, listed, how, 0)
        for form in forms:
            if len(form) < min_len:
                continue
            edits = max_edits if max_edits is not None else (1 if len(form) < 10 else 2)
            grams = bigrams(form)
            for n in range(len(form) - edits, len(form) + edits + 1):
                for l_form, listed, l_grams in self._by_len.get(n, ()):
                    # One edit removes at most three bigrams (a transposition
                    # does), so more than 3k missing means more than k edits.
                    if len(l_form) < min_len or len(l_grams - grams) > 3 * edits:
                        continue
                    d = damerau(form, l_form, edits)
                    prev = out.get(listed)
                    if d <= edits and (prev is None or (prev.how == "edit" and d < prev.distance)):
                        out[listed] = LookAlike(reg, listed, "edit", d)
            for n in range(max(min_len, len(form) - 8), len(form)):
                for l_form, listed, _ in self._by_len.get(n, ()):
                    if listed not in out and _bolted(form, l_form):
                        out[listed] = LookAlike(reg, listed, "contains", len(form) - n)
        return sorted(out.values(), key=lambda x: (x.distance, x.listed))


def label_ok(label: str) -> bool:
    return bool(_LABEL_OK.match(label)) and not label.startswith("-") and not label.endswith("-")
