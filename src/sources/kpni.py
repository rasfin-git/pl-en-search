from __future__ import annotations

import re
from typing import Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from src.models import SourceResult
from src.utils import DEFAULT_TIMEOUT, clean_text, make_session, normalize_name, unique_names, utc_today

KPNI_INDEX_URL = "https://www.nature.go.kr/kpni/index.do"
KPNI_SEARCH_URL = "https://www.nature.go.kr/kpni/SubIndex.do"


def _find_search_form(soup: BeautifulSoup):
    # Try to find a form that looks like a search form; fallback to first form
    for form in soup.find_all("form"):
        text = " ".join((form.get("id", ""), form.get("name", ""), form.get("action", ""))).lower()
        if any(k in text for k in ["search", "subindex", "list"]):
            return form
    return soup.find("form")


def _collect_form_data(form, scientific_name: str) -> Dict[str, str]:
    data: Dict[str, str] = {}
    if form is None:
        return data
    for inp in form.find_all("input"):
        name = inp.get("name")
        if not name:
            continue
        itype = (inp.get("type") or "text").lower()
        value = inp.get("value") or ""
        if itype in {"checkbox", "radio"}:
            if inp.has_attr("checked"):
                data[name] = value
            continue
        data[name] = value

    # Try to set a likely scientific-name query field
    candidate_names = []
    for inp in form.find_all(["input", "textarea"]):
        name = inp.get("name")
        if not name:
            continue
        lname = name.lower()
        if any(k in lname for k in ["sciname", "scientific", "sname", "search", "txt", "word", "name"]):
            candidate_names.append(name)
    # Prefer explicit scientific-name-like fields
    preferred = None
    for n in candidate_names:
        ln = n.lower()
        if "sc" in ln and "name" in ln:
            preferred = n
            break
    if preferred is None and candidate_names:
        # avoid obviously wrong fields
        for n in candidate_names:
            ln = n.lower()
            if any(k in ln for k in ["sciname", "scientific", "sname", "searchwd", "searchwrd", "searchword"]):
                preferred = n
                break
    if preferred is None and candidate_names:
        preferred = candidate_names[0]
    if preferred:
        data[preferred] = scientific_name

    # Common menu/action hints observed on KPNI-like sites; harmless if ignored
    for key, val in {
        "menuNo": data.get("menuNo") or "",
        "searchType": data.get("searchType") or "",
    }.items():
        if key in data and val:
            data[key] = val
    return data


def _extract_detail_links(html: str, base_url: str) -> List[str]:
    soup = BeautifulSoup(html, "lxml")
    links: List[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "SubIndex.do" in href or "view.do" in href or "read.do" in href:
            full = urljoin(base_url, href)
            if full not in links:
                links.append(full)
    return links


def _extract_scientific_name_from_detail(soup: BeautifulSoup) -> str:
    # Try table rows first
    label_patterns = [
        r"학명",
        r"정명\s*학명",
        r"Scientific\s*Name",
    ]
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        if len(cells) < 2:
            continue
        label = clean_text(cells[0].get_text(" ", strip=True))
        if any(re.search(p, label, re.IGNORECASE) for p in label_patterns):
            # prefer the second cell text; may contain korean + latin
            for cell in cells[1:]:
                text = clean_text(cell.get_text(" ", strip=True))
                if not text:
                    continue
                # Extract latin-like binomial + authorship if present
                m = re.search(r"([A-Z][a-z]+(?:\s+[a-z-]+){1,3}(?:\s+[A-Z][A-Za-z\.\-]+.*)?)", text)
                if m:
                    return normalize_name(m.group(1))
                return text
    # fallback: find italicized scientific name
    for em in soup.find_all(["i", "em"]):
        text = clean_text(em.get_text(" ", strip=True))
        if re.match(r"^[A-Z][a-z]+\s+[a-z-]+", text):
            return text
    return ""


def _extract_english_name_from_foreign_name_section(soup: BeautifulSoup) -> List[str]:
    """
    KPNI requirement: 해당 분류군의 영문명은 '외국명'의 '영문명'에 있어.
    We search for a section/table where a row/label indicates '외국명' and then find '영문명' inside/near it.
    """
    names: List[str] = []

    # Strategy 1: scan table rows. If row has '외국명' label, inspect nested table/text for 영문명
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            cells = tr.find_all(["th", "td"])
        if len(cells) < 2:
            continue
        label = clean_text(cells[0].get_text(" ", strip=True))
        if "외국명" not in label:
            continue
        value_cell = cells[1]

        # nested rows in foreign-name area
        nested_rows = value_cell.find_all("tr")
        if nested_rows:
            for ntr in nested_rows:
                ncells = ntr.find_all(["th", "td"])
                if len(ncells) < 2:
                    continue
                nlabel = clean_text(ncells[0].get_text(" ", strip=True))
                if "영문명" in nlabel:
                    val = clean_text(ncells[1].get_text(" ", strip=True))
                    names.extend(_split_names(val))
        # direct text pattern like 영문명 : xxx
        if not names:
            text = clean_text(value_cell.get_text(" ", strip=True))
            m = re.search(r"영문명\s*[:：]?\s*([^국일중]+)", text)
            if m:
                names.extend(_split_names(m.group(1)))
            # also try to split by labels
            for part in re.split(r"(영문명|일문명|중문명|국명)", text):
                pass

    # Strategy 2: any row whose label is exactly 영문명 (prefer one under foreign-name context by scanning nearby headings)
    if not names:
        # Find elements containing 외국명 then search subsequent 영문명 rows
        foreign_sections = []
        for el in soup.find_all(["th", "td", "h1", "h2", "h3", "h4", "strong", "span"]):
            if clean_text(el.get_text(" ", strip=True)) == "외국명" or "외국명" in clean_text(el.get_text(" ", strip=True)):
                foreign_sections.append(el)
        for sec in foreign_sections:
            # search within same table
            table = sec.find_parent("table")
            scope = table if table else soup
            for tr in scope.find_all("tr"):
                cells = tr.find_all(["th", "td"])
                if len(cells) < 2:
                    continue
                label = clean_text(cells[0].get_text(" ", strip=True))
                if label == "영문명" or label.endswith("영문명") or "영문명" in label:
                    val = clean_text(cells[1].get_text(" ", strip=True))
                    if val:
                        names.extend(_split_names(val))
            if names:
                break

    # Strategy 3: global fallback for 영문명 row (last resort)
    if not names:
        for tr in soup.find_all("tr"):
            cells = tr.find_all(["th", "td"])
            if len(cells) < 2:
                continue
            label = clean_text(cells[0].get_text(" ", strip=True))
            if label == "영문명":
                val = clean_text(cells[1].get_text(" ", strip=True))
                names.extend(_split_names(val))

    # Clean obvious non-english markers
    cleaned: List[str] = []
    for n in names:
        n = re.sub(r"^(영문명\s*[:：]?\s*)", "", n).strip()
        n = n.strip(" ;,/|")
        if not n:
            continue
        # skip placeholders
        if n in {"-", "--", "N/A", "n/a", "없음"}:
            continue
        # likely english/common name should contain latin letters
        if re.search(r"[A-Za-z]", n):
            cleaned.append(n)
    return unique_names(cleaned)


def _split_names(value: str) -> List[str]:
    if not value:
        return []
    value = clean_text(value)
    # split on common separators
    parts = re.split(r"[;|/\n]|,\s+(?=[A-Za-z])", value)
    out = []
    for p in parts:
        p = clean_text(p).strip(" ,;|/")
        if p:
            out.append(p)
    return out


def fetch(scientific_name: str) -> SourceResult:
    session = make_session()
    accessed = utc_today()
    res = SourceResult(
        source_key="kpni",
        source_name="국가표준식물목록 (KPNI)",
        source_home_url=KPNI_INDEX_URL,
        query_name=scientific_name,
        accessed_date=accessed,
        evidence_url=KPNI_INDEX_URL,
    )
    try:
        # Load index page to discover search form
        r = session.get(KPNI_INDEX_URL, timeout=DEFAULT_TIMEOUT)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "lxml")
        form = _find_search_form(soup)

        # Build request
        action = (form.get("action") if form else None) or KPNI_SEARCH_URL
        method = ((form.get("method") if form else "get") or "get").lower()
        action_url = urljoin(KPNI_INDEX_URL, action)
        form_data = _collect_form_data(form, scientific_name)

        # Ensure some common fields for KPNI-like searches if present names were not detected
        if not any(scientific_name == v for v in form_data.values()):
            # add common fallback keys (harmless extras)
            for k in ["searchWrd", "searchWord", "scName", "sciName", "txtSearch"]:
                form_data.setdefault(k, scientific_name)

        if method == "post":
            sr = session.post(action_url, data=form_data, timeout=DEFAULT_TIMEOUT)
        else:
            sr = session.get(action_url, params=form_data, timeout=DEFAULT_TIMEOUT)
        sr.raise_for_status()
        res.evidence_url = sr.url

        detail_links = _extract_detail_links(sr.text, sr.url)
        # Heuristic: keep likely detail pages and limit
        filtered = []
        for link in detail_links:
            if any(x in link.lower() for x in ["subindex.do", "view", "read", "detail"]):
                filtered.append(link)
        if not filtered:
            filtered = detail_links
        # remove duplicates preserving order
        seen = set()
        uniq_links = []
        for link in filtered:
            if link in seen:
                continue
            seen.add(link)
            uniq_links.append(link)
        uniq_links = uniq_links[:10]

        # If the search page itself contains detail-like content, try parse directly
        candidate_pages = [("search", sr.url, sr.text)]
        for link in uniq_links:
            try:
                dr = session.get(link, timeout=DEFAULT_TIMEOUT)
                if dr.ok and dr.text:
                    candidate_pages.append((link, dr.url, dr.text))
            except Exception:
                continue

        target = normalize_name(scientific_name).casefold()
        best_match = None  # (score, matched_name, names, url)
        for _, page_url, html in candidate_pages:
            psoup = BeautifulSoup(html, "lxml")
            matched_name = _extract_scientific_name_from_detail(psoup)
            names = _extract_english_name_from_foreign_name_section(psoup)
            text_blob = clean_text(psoup.get_text(" ", strip=True)).casefold()
            score = 0
            if matched_name:
                mn = normalize_name(matched_name).casefold()
                if mn == target:
                    score += 100
                elif target in mn or mn.startswith(target):
                    score += 60
            if target and target in text_blob:
                score += 20
            if names:
                score += 10
            if score > 0:
                cand = (score, matched_name, names, page_url)
                if best_match is None or cand[0] > best_match[0]:
                    best_match = cand

        if not best_match:
            # Try to detect explicit no-result message
            if any(msg in sr.text for msg in ["검색결과가 없습니다", "자료가 없습니다", "결과가 없습니다"]):
                res.status = "NOT_FOUND"
                res.error_message = "No KPNI search result"
                return res
            res.status = "NOT_FOUND"
            res.error_message = "Could not confirm matching KPNI record"
            return res

        _, matched_name, names, page_url = best_match
        res.matched_name = normalize_name(matched_name) or scientific_name
        res.evidence_url = page_url
        res.english_names = unique_names(names)
        res.status = "OK" if res.english_names else "NO_ENGLISH_NAME"
        return res
    except Exception as e:
        res.status = "ERROR"
        res.error_message = str(e)
        return res
