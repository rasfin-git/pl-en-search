from __future__ import annotations

import re
from typing import List
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from src.models import SourceResult
from src.utils import DEFAULT_TIMEOUT, clean_text, make_session, normalize_name, unique_names, utc_today

MPNS_BASE = "https://mpns.science.kew.org"
MPNS_PORTAL = f"{MPNS_BASE}/mpns-portal/"
MPNS_SEARCH = f"{MPNS_BASE}/mpns-portal/search"


def _extract_names_from_text(text: str) -> List[str]:
    # Look for common English labels in plain text
    names: List[str] = []
    patterns = [
        r"English\s*(?:common\s*)?name[s]?\s*[:\-]\s*([^\n\r]+)",
        r"Common\s*name[s]?\s*[:\-]\s*([^\n\r]+)",
        r"Vernacular\s*name[s]?\s*[:\-]\s*([^\n\r]+)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            chunk = clean_text(m.group(1))
            for part in re.split(r"[;|]", chunk):
                part = clean_text(part)
                if part and re.search(r"[A-Za-z]", part):
                    # filter obvious non-english script-heavy entries
                    latin_letters = len(re.findall(r"[A-Za-z]", part))
                    if latin_letters >= max(3, len(part) // 4):
                        names.append(part)
    return unique_names(names)


def _extract_from_html(html: str) -> tuple[str, List[str]]:
    soup = BeautifulSoup(html, "lxml")
    names: List[str] = []

    # Try tables with label/value rows
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        if len(cells) < 2:
            continue
        label = clean_text(cells[0].get_text(" ", strip=True)).lower()
        value = clean_text(cells[1].get_text(" ", strip=True))
        if not value:
            continue
        if any(k in label for k in ["english", "common name", "vernacular"]):
            # Keep English-like values
            for part in re.split(r"[;|/]", value):
                part = clean_text(part)
                if part and re.search(r"[A-Za-z]", part):
                    names.append(part)

    # Try definition lists
    for dl in soup.find_all("dl"):
        dts = dl.find_all("dt")
        for dt in dts:
            label = clean_text(dt.get_text(" ", strip=True)).lower()
            dd = dt.find_next_sibling("dd")
            if not dd:
                continue
            value = clean_text(dd.get_text(" ", strip=True))
            if not value:
                continue
            if any(k in label for k in ["english", "common name", "vernacular"]):
                for part in re.split(r"[;|/]", value):
                    part = clean_text(part)
                    if part and re.search(r"[A-Za-z]", part):
                        names.append(part)

    # Fallback: text scan
    if not names:
        names.extend(_extract_names_from_text(soup.get_text("\n", strip=True)))

    # Try to extract scientific name
    matched_name = ""
    # look for italic binomial near top
    for em in soup.find_all(["i", "em"]):
        t = clean_text(em.get_text(" ", strip=True))
        if re.match(r"^[A-Z][a-z]+\s+[a-z-]+", t):
            matched_name = t
            break
    if not matched_name:
        # meta/title fallback
        title = soup.find("title")
        if title:
            t = clean_text(title.get_text(" ", strip=True))
            m = re.search(r"([A-Z][a-z]+\s+[a-z-]+(?:\s+[A-Za-z.\-]+)*)", t)
            if m:
                matched_name = m.group(1)

    return normalize_name(matched_name), unique_names(names)


def fetch(scientific_name: str) -> SourceResult:
    session = make_session()
    accessed = utc_today()
    res = SourceResult(
        source_key="mpns",
        source_name="MPNS",
        source_home_url=MPNS_PORTAL,
        query_name=scientific_name,
        accessed_date=accessed,
        evidence_url=MPNS_PORTAL,
    )
    try:
        # Try a few likely query patterns for the MPNS portal
        attempts = [
            ("get", MPNS_SEARCH, {"q": scientific_name}),
            ("get", MPNS_SEARCH, {"name": scientific_name}),
            ("get", MPNS_SEARCH, {"scientificName": scientific_name}),
            ("get", MPNS_PORTAL, {"q": scientific_name}),
            ("get", MPNS_PORTAL, {"name": scientific_name}),
            ("get", f"{MPNS_BASE}/mpns-portal/plantDetail", {"plantName": scientific_name}),
        ]

        last_response = None
        for method, url, params in attempts:
            try:
                r = session.get(url, params=params, timeout=DEFAULT_TIMEOUT)
                last_response = r
                if not r.ok:
                    continue
                res.evidence_url = r.url
                html = r.text or ""
                # Skip obvious empty landing pages with no query result
                if scientific_name.lower() not in html.lower() and "no results" not in html.lower():
                    # might still be a generic page; continue trying
                    # but keep as potential evidence url
                    pass

                matched_name, names = _extract_from_html(html)
                if matched_name or names or "result" in html.lower():
                    # If page looks like search results with links, follow a likely detail link
                    soup = BeautifulSoup(html, "lxml")
                    # if no names found, try follow detail links
                    if not names:
                        detail_links = []
                        for a in soup.find_all("a", href=True):
                            href = a["href"]
                            text = clean_text(a.get_text(" ", strip=True)).lower()
                            if ("plant" in href.lower() and "detail" in href.lower()) or (scientific_name.split()[0].lower() in text):
                                full = urljoin(url, href)
                                if full not in detail_links:
                                    detail_links.append(full)
                        for link in detail_links[:5]:
                            try:
                                dr = session.get(link, timeout=DEFAULT_TIMEOUT)
                                if not dr.ok:
                                    continue
                                m2, n2 = _extract_from_html(dr.text)
                                if m2 or n2:
                                    res.evidence_url = dr.url
                                    res.matched_name = m2 or matched_name or scientific_name
                                    res.english_names = unique_names(n2 or names)
                                    if res.english_names:
                                        res.status = "OK"
                                    else:
                                        # matched page but no English common name field
                                        res.status = "NO_ENGLISH_NAME"
                                    return res
                            except Exception:
                                continue

                    if matched_name or names:
                        res.matched_name = matched_name or scientific_name
                        res.english_names = unique_names(names)
                        # If we at least landed on a page that mentions the plant but no english names parsed
                        if res.english_names:
                            res.status = "OK"
                        else:
                            # Determine if not found vs no english name
                            low = html.lower()
                            if "no results" in low or "no records" in low:
                                res.status = "NOT_FOUND"
                                res.error_message = "No MPNS results"
                            else:
                                res.status = "NO_ENGLISH_NAME"
                        return res
            except Exception:
                continue

        # Last resort: report based on last response
        if last_response is not None:
            res.evidence_url = last_response.url or res.evidence_url
            if last_response.status_code == 404:
                res.status = "NOT_FOUND"
                res.error_message = "MPNS endpoint not found"
            else:
                # Portal may be dynamic/unparseable
                res.status = "ERROR"
                res.error_message = f"MPNS query could not be parsed (HTTP {last_response.status_code})"
            return res

        res.status = "ERROR"
        res.error_message = "No MPNS response"
        return res
    except Exception as e:
        res.status = "ERROR"
        res.error_message = str(e)
        return res
