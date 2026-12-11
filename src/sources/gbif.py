from __future__ import annotations

from typing import Any, Dict, List

from src.models import SourceResult
from src.utils import DEFAULT_TIMEOUT, make_session, normalize_name, unique_names, utc_today

GBIF_MATCH_URL = "https://api.gbif.org/v1/species/match"
GBIF_VERNACULAR_URL = "https://api.gbif.org/v1/species/{usage_key}/vernacularNames"
GBIF_SPECIES_PAGE = "https://www.gbif.org/species/{usage_key}"


def fetch(scientific_name: str) -> SourceResult:
    session = make_session()
    accessed = utc_today()
    res = SourceResult(
        source_key="gbif",
        source_name="GBIF",
        source_home_url="https://www.gbif.org/",
        query_name=scientific_name,
        accessed_date=accessed,
        evidence_url=f"{GBIF_MATCH_URL}?name={scientific_name}",
    )
    try:
        m = session.get(
            GBIF_MATCH_URL,
            params={"name": scientific_name, "verbose": "true"},
            timeout=DEFAULT_TIMEOUT,
        )
        res.evidence_url = m.url
        m.raise_for_status()
        data: Dict[str, Any] = m.json() or {}

        match_type = str(data.get("matchType") or "").upper()
        usage_key = data.get("usageKey") or data.get("speciesKey")
        matched_name = (
            data.get("scientificName")
            or data.get("canonicalName")
            or data.get("species")
            or ""
        )
        res.matched_name = normalize_name(matched_name)

        if match_type == "NONE" or not usage_key:
            res.status = "NOT_FOUND"
            res.error_message = f"GBIF matchType={match_type or 'UNKNOWN'}"
            return res

        # vernacular names (paginate conservatively)
        names: List[str] = []
        limit = 100
        offset = 0
        end_of_records = False
        page_guard = 0
        while not end_of_records and page_guard < 20:
            page_guard += 1
            vr = session.get(
                GBIF_VERNACULAR_URL.format(usage_key=usage_key),
                params={"limit": limit, "offset": offset},
                timeout=DEFAULT_TIMEOUT,
            )
            vr.raise_for_status()
            vdata = vr.json() or {}
            results = vdata.get("results") or []
            for item in results:
                lang = str(item.get("language") or "").strip().lower()
                vname = normalize_name(str(item.get("vernacularName") or ""))
                if not vname:
                    continue
                if lang in {"eng", "en", "english"}:
                    names.append(vname)
            end_of_records = bool(vdata.get("endOfRecords"))
            if end_of_records:
                break
            offset += limit
            if len(results) == 0:
                break

        # Also include direct fields if present (rare)
        for key in ("vernacularName",):
            v = data.get(key)
            if isinstance(v, str) and normalize_name(v):
                names.append(normalize_name(v))

        res.english_names = unique_names(names)
        res.evidence_url = GBIF_SPECIES_PAGE.format(usage_key=usage_key)
        res.status = "OK" if res.english_names else "NO_ENGLISH_NAME"
        return res
    except Exception as e:
        res.status = "ERROR"
        res.error_message = str(e)
        return res
