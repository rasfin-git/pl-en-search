from __future__ import annotations

from typing import Any, Dict, List

from src.models import SourceResult
from src.utils import DEFAULT_TIMEOUT, make_session, normalize_name, unique_names, utc_today

ITIS_SEARCH_URL = "https://www.itis.gov/ITISWebService/jsonservice/searchByScientificName"
ITIS_COMMON_NAMES_URL = "https://www.itis.gov/ITISWebService/jsonservice/getCommonNamesFromTSN"
ITIS_RECORD_URL = "https://www.itis.gov/servlet/SingleRpt/SingleRpt?search_topic=TSN&search_value={tsn}"


def _extract_tsn(search_payload: Dict[str, Any], scientific_name: str) -> Dict[str, Any]:
    matches = (((search_payload.get("scientificNames") or [None])[0]) or {})
    # ITIS structure: {"scientificNames":[{"scientificName":...}]} or sometimes direct list.
    # Handle both shapes.
    candidates: List[Dict[str, Any]] = []
    if isinstance(search_payload.get("scientificNames"), list):
        # sometimes list of name objects
        for item in search_payload.get("scientificNames") or []:
            if isinstance(item, dict) and (item.get("tsn") or item.get("combinedName")):
                candidates.append(item)
    # Fallback: some responses nest differently
    if not candidates and isinstance(search_payload.get("scientificNames"), dict):
        candidates.append(search_payload["scientificNames"])

    target = normalize_name(scientific_name).casefold()
    best = None
    for c in candidates:
        combined = normalize_name(str(c.get("combinedName") or c.get("scientificName") or ""))
        tsn = str(c.get("tsn") or "").strip()
        if not tsn:
            continue
        item = {"tsn": tsn, "combinedName": combined}
        if combined.casefold() == target:
            return item
        if best is None:
            best = item
        # prefer exact-ish genus+species match
        if target and combined.casefold().startswith(target):
            best = item
    return best or {}


def fetch(scientific_name: str) -> SourceResult:
    session = make_session()
    accessed = utc_today()
    res = SourceResult(
        source_key="itis",
        source_name="ITIS",
        source_home_url="https://www.itis.gov/",
        query_name=scientific_name,
        accessed_date=accessed,
        evidence_url=ITIS_SEARCH_URL,
    )
    try:
        sr = session.get(
            ITIS_SEARCH_URL,
            params={"srchKey": scientific_name},
            timeout=DEFAULT_TIMEOUT,
        )
        res.evidence_url = sr.url
        sr.raise_for_status()
        data = sr.json() or {}
        match = _extract_tsn(data, scientific_name)
        tsn = str(match.get("tsn") or "").strip()
        matched_name = normalize_name(str(match.get("combinedName") or ""))
        if not tsn:
            res.status = "NOT_FOUND"
            res.error_message = "No TSN match"
            return res

        res.matched_name = matched_name or scientific_name
        res.evidence_url = ITIS_RECORD_URL.format(tsn=tsn)

        cr = session.get(ITIS_COMMON_NAMES_URL, params={"tsn": tsn}, timeout=DEFAULT_TIMEOUT)
        cr.raise_for_status()
        cdata = cr.json() or {}

        names: List[str] = []
        common_names = cdata.get("commonNames")
        if isinstance(common_names, list):
            for item in common_names:
                if not isinstance(item, dict):
                    continue
                lang = str(item.get("language") or "").strip().lower()
                name = normalize_name(str(item.get("commonName") or ""))
                if not name:
                    continue
                # ITIS commonly uses 'English'/'en'
                if lang in {"english", "en", "eng"}:
                    names.append(name)
        elif isinstance(common_names, dict):
            # Some responses may be a single object
            lang = str(common_names.get("language") or "").strip().lower()
            name = normalize_name(str(common_names.get("commonName") or ""))
            if name and lang in {"english", "en", "eng"}:
                names.append(name)

        res.english_names = unique_names(names)
        res.status = "OK" if res.english_names else "NO_ENGLISH_NAME"
        return res
    except Exception as e:
        res.status = "ERROR"
        res.error_message = str(e)
        return res
