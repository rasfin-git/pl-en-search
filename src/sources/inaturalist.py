from __future__ import annotations

from typing import Any, Dict, List

from src.models import SourceResult
from src.utils import DEFAULT_TIMEOUT, make_session, normalize_name, unique_names, utc_today

INAT_TAXA_URL = "https://api.inaturalist.org/v1/taxa"


def _score_match(taxon: Dict[str, Any], scientific_name: str) -> int:
    target = normalize_name(scientific_name).casefold()
    name = normalize_name(str(taxon.get("name") or "")).casefold()
    score = 0
    if name == target:
        score += 100
    elif name.startswith(target) or target.startswith(name):
        score += 50
    # Prefer exact rank species/subspecies when possible but don't require
    rank = str(taxon.get("rank") or "").lower()
    if rank in {"species", "subspecies", "variety", "form", "genus"}:
        score += 5
    # Prefer active taxa
    if taxon.get("is_active"):
        score += 2
    return score


def fetch(scientific_name: str) -> SourceResult:
    session = make_session()
    accessed = utc_today()
    res = SourceResult(
        source_key="inat",
        source_name="iNaturalist",
        source_home_url="https://www.inaturalist.org/taxa",
        query_name=scientific_name,
        accessed_date=accessed,
        evidence_url=INAT_TAXA_URL,
    )
    try:
        # Request english locale and all_names to expose vernacular names
        r = session.get(
            INAT_TAXA_URL,
            params={
                "q": scientific_name,
                "per_page": 10,
                "locale": "en",
                "all_names": "true",
            },
            timeout=DEFAULT_TIMEOUT,
        )
        res.evidence_url = r.url
        r.raise_for_status()
        data = r.json() or {}
        results = data.get("results") or []
        if not results:
            res.status = "NOT_FOUND"
            res.error_message = "No taxa results"
            return res

        # Pick best match
        best = max(results, key=lambda t: _score_match(t, scientific_name))
        res.matched_name = normalize_name(str(best.get("name") or "")) or scientific_name
        taxon_id = best.get("id")
        if taxon_id:
            res.evidence_url = f"https://www.inaturalist.org/taxa/{taxon_id}"

        names: List[str] = []
        pref = best.get("preferred_common_name")
        if isinstance(pref, str) and normalize_name(pref):
            names.append(normalize_name(pref))

        # If all_names not present in list result, fetch detail
        taxon_names = best.get("names")
        if not isinstance(taxon_names, list) and taxon_id:
            dr = session.get(
                f"{INAT_TAXA_URL}/{taxon_id}",
                params={"locale": "en", "all_names": "true"},
                timeout=DEFAULT_TIMEOUT,
            )
            if dr.ok:
                ddata = dr.json() or {}
                dresults = ddata.get("results") or []
                if dresults and isinstance(dresults[0], dict):
                    taxon_names = dresults[0].get("names")
                    if not pref:
                        pref2 = dresults[0].get("preferred_common_name")
                        if isinstance(pref2, str) and normalize_name(pref2):
                            names.append(normalize_name(pref2))

        if isinstance(taxon_names, list):
            for item in taxon_names:
                if not isinstance(item, dict):
                    continue
                # iNaturalist names entries often have locale/lexicon/is_valid
                locale = str(item.get("locale") or "").lower()
                lexicon = str(item.get("lexicon") or "").lower()
                name = normalize_name(str(item.get("name") or ""))
                if not name:
                    continue
                is_english = (
                    locale.startswith("en")
                    or lexicon in {"english", "english (english)", "english name"}
                )
                if is_english:
                    names.append(name)

        res.english_names = unique_names(names)
        res.status = "OK" if res.english_names else "NO_ENGLISH_NAME"
        return res
    except Exception as e:
        res.status = "ERROR"
        res.error_message = str(e)
        return res
