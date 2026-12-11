from __future__ import annotations

from typing import Any, Dict, List, Optional
from xml.etree import ElementTree as ET

from src.models import SourceResult
from src.utils import DEFAULT_TIMEOUT, make_session, normalize_name, unique_names, utc_today

NCBI_ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
NCBI_ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
NCBI_EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
NCBI_BROWSER_URL = "https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id={taxid}"


def _text(elem: Optional[ET.Element], path: str) -> str:
    if elem is None:
        return ""
    found = elem.find(path)
    return normalize_name(found.text if found is not None and found.text else "")


def fetch(scientific_name: str) -> SourceResult:
    session = make_session()
    accessed = utc_today()
    res = SourceResult(
        source_key="ncbi",
        source_name="NCBI Taxonomy Browser",
        source_home_url="https://www.ncbi.nlm.nih.gov/datasets/taxonomy/browser/",
        query_name=scientific_name,
        accessed_date=accessed,
        evidence_url=f"https://www.ncbi.nlm.nih.gov/datasets/taxonomy/browser/?search={scientific_name}",
    )
    try:
        # 1) ESearch
        er = session.get(
            NCBI_ESEARCH,
            params={"db": "taxonomy", "term": scientific_name, "retmode": "json"},
            timeout=DEFAULT_TIMEOUT,
        )
        er.raise_for_status()
        edata = er.json() or {}
        idlist = (((edata.get("esearchresult") or {}).get("idlist")) or [])
        if not idlist:
            res.status = "NOT_FOUND"
            res.error_message = "No taxonomy ID found"
            return res

        # Prefer exact matching name via esummary if multiple IDs
        chosen_id = str(idlist[0])
        matched_name = ""
        if len(idlist) > 1:
            sr = session.get(
                NCBI_ESUMMARY,
                params={"db": "taxonomy", "id": ",".join(idlist[:10]), "retmode": "json"},
                timeout=DEFAULT_TIMEOUT,
            )
            if sr.ok:
                sdata = sr.json() or {}
                result = sdata.get("result") or {}
                target = normalize_name(scientific_name).casefold()
                for tid in result.get("uids", []):
                    item = result.get(str(tid), {})
                    sname = normalize_name(str(item.get("scientificname") or ""))
                    if sname.casefold() == target:
                        chosen_id = str(tid)
                        matched_name = sname
                        break
                if not matched_name:
                    # fallback to first uid
                    first = result.get(str(result.get("uids", [chosen_id])[0]), {})
                    matched_name = normalize_name(str(first.get("scientificname") or ""))

        # 2) EFetch for richer names (common names, genbank common name)
        fr = session.get(
            NCBI_EFETCH,
            params={"db": "taxonomy", "id": chosen_id, "retmode": "xml"},
            timeout=DEFAULT_TIMEOUT,
        )
        fr.raise_for_status()
        root = ET.fromstring(fr.text)
        taxon = root.find(".//Taxon")
        if taxon is None:
            res.status = "NOT_FOUND"
            res.error_message = "Taxon record missing"
            return res

        sci_name = _text(taxon, "ScientificName")
        # Build full name with authority if available
        authority = _text(taxon, "Authority") or _text(taxon, ".//Authority")
        # Authority may duplicate scientific name; keep clean
        full_name = sci_name
        if authority and authority.casefold() != sci_name.casefold():
            # Some authority fields already include the name; avoid duplication.
            if sci_name and sci_name.casefold() in authority.casefold():
                full_name = authority
            else:
                full_name = f"{sci_name} {authority}".strip()
        res.matched_name = normalize_name(full_name or matched_name or scientific_name)
        res.evidence_url = NCBI_BROWSER_URL.format(taxid=chosen_id)

        names: List[str] = []
        # Common name fields
        for tag in ("GenbankCommonName", "CommonName", "BlastName"):
            val = _text(taxon, tag)
            if val:
                names.append(val)

        # Other names in OtherNames container
        other = taxon.find("OtherNames")
        if other is not None:
            for child in list(other):
                tag = (child.tag or "").strip()
                txt = normalize_name(child.text or "")
                if not txt:
                    continue
                # Keep only common-name-like English labels
                if tag in {"GenbankCommonName", "CommonName", "BlastName"}:
                    names.append(txt)
                # Sometimes <Name><ClassCDE>...</ClassCDE><DispName>...</DispName> appears
                if tag == "Name":
                    class_cde = normalize_name(child.findtext("ClassCDE") or "")
                    disp = normalize_name(child.findtext("DispName") or "")
                    if disp and class_cde.lower() in {"genbank common name", "common name"}:
                        names.append(disp)

        res.english_names = unique_names(names)
        res.status = "OK" if res.english_names else "NO_ENGLISH_NAME"
        return res
    except Exception as e:
        res.status = "ERROR"
        res.error_message = str(e)
        return res
