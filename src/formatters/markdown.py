from __future__ import annotations

from typing import List

from src.models import SourceResult
from src.utils import unique_names
from src.formatters.vancouver import format_references


def _md_escape_cell(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def render_summary(query_name: str, accessed_date: str, results: List[SourceResult]) -> str:
    combined: List[str] = []
    for r in results:
        if r.status == "OK" and r.english_names:
            combined.extend(r.english_names)
    combined = unique_names(combined)

    lines: List[str] = []
    lines.append("## Plant English Name Lookup")
    lines.append(f"- Query (scientific name): `{_md_escape_cell(query_name)}`")
    lines.append(f"- Accessed date: {accessed_date} (UTC)")
    lines.append("")
    lines.append("### English / Common / Vernacular names (combined)")
    if combined:
        for name in combined:
            lines.append(f"- {name}")
    else:
        lines.append("- 없음")
    lines.append("")
    lines.append("### Results")
    lines.append("| Source | English/Common/Vernacular name(s) |")
    lines.append("|---|---|")
    for r in results:
        lines.append(f"| {_md_escape_cell(r.source_name)} | {_md_escape_cell(r.display_names())} |")
    lines.append("")
    lines.append(format_references(results))
    lines.append("")
    return "\n".join(lines)
