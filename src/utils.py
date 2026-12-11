from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable, List, Optional

import requests

DEFAULT_TIMEOUT = 20
USER_AGENT = (
    "plant-english-name-lookup/1.0 (+https://github.com/actions; "
    "scientific-name vernacular lookup)"
)


def utc_today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/json,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.8,ko;q=0.6",
        }
    )
    return s


def normalize_name(value: str) -> str:
    value = re.sub(r"\s+", " ", (value or "").strip())
    return value


def normalize_key(value: str) -> str:
    return normalize_name(value).casefold()


def unique_names(names: Iterable[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for name in names:
        n = normalize_name(name)
        if not n:
            continue
        k = normalize_key(n)
        if k in seen:
            continue
        seen.add(k)
        out.append(n)
    return out


def is_probably_english_label(label: Optional[str]) -> bool:
    if not label:
        return False
    v = normalize_key(label)
    return v in {
        "en",
        "eng",
        "english",
        "english name",
        "common name",
        "common names",
        "vernacular name",
        "vernacular names",
        "genbank common name",
        "blast name",
    }


def clean_text(value: str) -> str:
    # Remove soft hyphens and normalize whitespace
    value = (value or "").replace("\xa0", " ")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def html_to_text(node) -> str:
    # BeautifulSoup node -> text
    return clean_text(node.get_text(" ", strip=True)) if node is not None else ""
