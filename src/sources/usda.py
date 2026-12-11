from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from src.models import SourceResult
from src.utils import DEFAULT_TIMEOUT, clean_text, make_session, normalize_name, unique_names, utc_today

USDA_HOME = "https://plants.sc.egov.usda.gov/"
# Known API-style endpoint used by PLANTS SPA in many deployments (may change)
USDA_API_CANDIDATES = [
    "https://plants.sc.egov.usda.gov/api/PlantProfile",
    "https://plants.sc.egov.usda.gov/api/PlantSearch",
    "https://plantsservices.sc.egov.usda.gov/api/PlantProfile",
    "https://plantsservices.sc.egov.usda.gov/api/PlantSearch",
]


def _extract_from_profile_json(data: Any, scientific_name: str) -> tuple[str, List[str]]:
    matched = ""
    names: List[str] = []
    target = normalize_name(scientific_name).casefold()

    def walk(obj: Any):
        nonlocal matched
        if isinstance(obj, dict):
            # try to capture scientific name
            for k in ["ScientificName", "scientificName", "Scientific Name", "scientific_name"]:
                v = obj.get(k)
                if isinstance(v, str) and normalize_name(v):
                    cand = normalize_name(v)
                    if not matched:
                        matched = cand
                    elif cand.casefold() == target:
                        matched = cand
            # try to capture common names
            for k, v in obj.items():
                lk = str(k).lower()
                if isinstance(v, str):
                    if "common" in lk and "name" in lk:
                        nv = normalize_name(v)
                        if nv and re.search(r"[A-Za-z]", nv):
                            names.append(nv)
                elif isinstance(v, list) and ("common" in lk and "name" in lk):
                    for item in v:
                        if isinstance(item, str):
                            nv = normalize_name(item)
                            if nv and re.search(r"[A-Za-z]", nv):
                                names.append(nv)
                        elif isinstance(item, dict):
                            for kk in ["CommonName", "commonName", "name", "vernacularName"]:
                                vv = item.get(kk)
                                if isinstance(vv, str):
                                    nv = normalize_name(vv)
                                    if nv and re.search(r"[A-Za-z]", nv):
                                        names.append(nv)
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(data)
    # de-dup while preserving order
    return normalize_name(matched), unique_names(names)


def _extract_from_html(html: str) -> tuple[str, List[str]]:
    soup = BeautifulSoup(html, "lxml")
    names: List[str] = []
    matched = ""

    # Title/meta
    title = soup.find("title")
    if title:
        t = clean_text(title.get_text(" ", strip=True))
        m = re.search(r"([A-Z][a-z]+\s+[a-z-]+(?:\s+[A-Za-z.\-]+)*)", t)
        if m:
            matched = m.group(1)

    # Label/value extraction
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        if len(cells) < 2:
            continue
        label = clean_text(cells[0].get_text(" ", strip=True)).lower()
        value = clean_text(cells[1].get_text(" ", strip=True))
        if not value:
            continue
        if "scientific name" in label and not matched:
            matched = value
        if "common name" in label:
            for part in re.split(r"[;,|/]", value):
                part = clean_text(part)
                if part and re.search(r"[A-Za-z]", part):
                    names.append(part)

    # Generic text pattern
    text = soup.get_text("\n", strip=True)
    if not matched:
        m = re.search(r"Scientific\s*Name\s*[:\-]?\s*([A-Z][a-z]+\s+[a-z-]+[^\n]*)", text)
        if m:
            matched = clean_text(m.group(1))
    for m in re.finditer(r"Common\s*Name[s]?\s*[:\-]?\s*([^\n]+)", text, flags=re.IGNORECASE):
        for part in re.split(r"[;,|/]", clean_text(m.group(1))):
            part = clean_text(part)
            if part and re.search(r"[A-Za-z]", part):
                names.append(part)

    return normalize_name(matched), unique_names(names)


def fetch(scientific_name: str) -> SourceResult:
    session = make_session()
    accessed = utc_today()
    res = SourceResult(
        source_key="usda",
        source_name="USDA PLANTS",
        source_home_url=USDA_HOME,
        query_name=scientific_name,
        accessed_date=accessed,
        evidence_url=USDA_HOME,
    )
    try:
        # 1) Try known API candidates (best effort, may fail if endpoints changed)
        for url in USDA_API_CANDIDATES:
            try:
                # Try common param shapes
                param_variants = [
                    {"scientificName": scientific_name},
                    {"searchText": scientific_name},
                    {"query": scientific_name},
                    {"ScientificName": scientific_name},
                ]
                for params in param_variants:
                    r = session.get(url, params=params, timeout=DEFAULT_TIMEOUT)
                    if not r.ok:
                        continue
                    ctype = (r.headers.get("content-type") or "").lower()
                    if "json" not in ctype:
                        continue
                    data = r.json()
                    matched, names = _extract_from_profile_json(data, scientific_name)
                    # Heuristic: accept if we got something meaningful
                    if matched or names:
                        res.evidence_url = r.url
                        res.matched_name = matched or scientific_name
                        res.english_names = names
                        res.status = "OK" if names else "NO_ENGLISH_NAME"
                        return res
            except Exception:
                continue

        # 2) Fallback: fetch home page and attempt to discover links/scripts containing API hints
        home = session.get(USDA_HOME, timeout=DEFAULT_TIMEOUT)
        home.raise_for_status()
        res.evidence_url = home.url
        html = home.text or ""
        soup = BeautifulSoup(html, "lxml")

        # Try to find obvious search links with query params
        candidate_links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "plant" in href.lower() and "search" in href.lower():
                candidate_links.append(urljoin(home.url, href))
        # Try embedded script URLs for hints (not executing JS)
        for script in soup.find_all("script", src=True):
            src = script["src"]
            if "api" in src.lower() or "plant" in src.lower():
                candidate_links.append(urljoin(home.url, src))

        # Try a direct search-like URL pattern on the site
        candidate_links.extend([
            urljoin(USDA_HOME, f"home/plantProfile?symbol="),
            urljoin(USDA_HOME, f"home"),
        ])

        # 3) HTML scrape fallback (may not contain dynamic results)
        matched, names = _extract_from_html(html)
        if matched or names:
            res.matched_name = matched or scientific_name
            res.english_names = names
            res.status = "OK" if names else "NO_ENGLISH_NAME"
            return res

        # 4) Try old-site style path guess (sometimes redirects differ)
        # This is a best-effort probe; not guaranteed.
        guess_urls = [
            urljoin(USDA_HOME, "home/plantProfile?symbol="),
        ]
        for _ in guess_urls:
            pass

        # If no parseable result, return a clear unavailable status for this source.
        res.status = "ERROR"
        res.error_message = "USDA PLANTS 자동 조회 실패(동적 페이지/API 엔드포인트 확인 필요)"
        return res
    except Exception as e:
        res.status = "ERROR"
        res.error_message = str(e)
        return res
