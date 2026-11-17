"""Domain registration date over RDAP (RFC 9082/9083), read-only and opt-in.

The IANA bootstrap file (RFC 9224, ``data.iana.org/rdap/dns.json``) maps a
TLD to its registry's RDAP base URL. One GET to the bootstrap, one GET to the
registry, and the ``registration`` event gives the creation date. Nothing is
sent but the domain name.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from typing import Any

BOOTSTRAP = "https://data.iana.org/rdap/dns.json"

Fetch = Callable[[str], bytes]


class RdapError(RuntimeError):
    pass


def base_for(bootstrap: dict[str, Any], domain: str) -> str:
    labels = domain.lower().rstrip(".").split(".")
    best = ("", "")
    for entry in bootstrap.get("services", []):
        tlds, urls = entry[0], entry[1]
        for t in tlds:
            t = t.lower()
            if (domain.endswith("." + t) or domain == t) and len(t) > len(best[0]):
                https = [u for u in urls if u.startswith("https://")]
                if https:
                    best = (t, https[0])
    if not best[1]:
        raise RdapError(f"no RDAP service for .{labels[-1]}")
    return best[1] if best[1].endswith("/") else best[1] + "/"


def registration_date(doc: dict[str, Any]) -> dt.date | None:
    for ev in doc.get("events", []):
        if ev.get("eventAction") == "registration" and ev.get("eventDate"):
            s = str(ev["eventDate"]).replace("Z", "+00:00")
            return dt.datetime.fromisoformat(s).astimezone(dt.UTC).date()
    return None


def lookup(domain: str, get: Fetch, bootstrap: dict[str, Any] | None = None) -> dt.date | None:
    if bootstrap is None:
        bootstrap = json.loads(get(BOOTSTRAP))
    url = base_for(bootstrap, domain) + "domain/" + domain
    try:
        doc = json.loads(get(url))
    except (ValueError, OSError) as e:
        raise RdapError(f"RDAP lookup failed for {domain}: {e}") from e
    return registration_date(doc)
