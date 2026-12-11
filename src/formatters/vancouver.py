from __future__ import annotations

from typing import List

from src.models import SourceResult


def _escape_md_text(text: str) -> str:
    # Minimal escaping for markdown table/text contexts in references
    return (text or "").replace("\n", " ").strip()


def _reference_title(result: SourceResult) -> str:
    name = _escape_md_text(result.reference_scientific_name() or result.query_name)
    if result.source_key == "kpni":
        return f"국가표준식물목록. {name} [Internet]."
    if result.source_key == "gbif":
        return f"GBIF Secretariat. GBIF Backbone Taxonomy: {name} [Internet]."
    if result.source_key == "mpns":
        return f"Medicinal Plant Names Services (MPNS). {name} [Internet]."
    if result.source_key == "itis":
        return f"Integrated Taxonomic Information System (ITIS). {name} [Internet]."
    if result.source_key == "usda":
        return f"USDA, NRCS. The PLANTS Database: {name} [Internet]."
    if result.source_key == "ncbi":
        return f"National Center for Biotechnology Information. NCBI Taxonomy Browser: {name} [Internet]."
    if result.source_key == "inat":
        return f"iNaturalist. {name} [Internet]."
    return f"{result.source_name}. {name} [Internet]."


def _publisher(result: SourceResult) -> str:
    if result.source_key == "kpni":
        return "산림청 국립수목원 ;"
    if result.source_key == "gbif":
        return "Copenhagen: Global Biodiversity Information Facility;"
    if result.source_key == "mpns":
        return "Kew: Royal Botanic Gardens, Kew;"
    if result.source_key == "itis":
        return "Reston (VA): Integrated Taxonomic Information System;"
    if result.source_key == "usda":
        return "Greensboro (NC): National Plant Data Team;"
    if result.source_key == "ncbi":
        return "Bethesda (MD): National Library of Medicine (US);"
    if result.source_key == "inat":
        return "[place unknown]: iNaturalist;"
    return "[place unknown]: [publisher unknown];"


def format_reference(result: SourceResult) -> str:
    cited = result.accessed_date or "n.d."
    url = _escape_md_text(result.evidence_url or result.source_home_url)
    title = _reference_title(result)
    publisher = _publisher(result)
    ref = f"{title} {publisher} [cited {cited}]. Available from: {url}"

    if result.status in {"ERROR", "NOT_FOUND"} and (result.error_message or result.status == "ERROR"):
        # User requested: include failed sources and mark with note
        # Keep message generic in output as requested.
        ref += " 확인불가: 접속 불가 또는 검색 실패"
    return ref


def format_references(results: List[SourceResult]) -> str:
    lines = ["### References (Vancouver style)"]
    for i, result in enumerate(results, start=1):
        lines.append(f"{i}. {format_reference(result)}")
    return "\n".join(lines)
