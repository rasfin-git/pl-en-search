from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class SourceResult:
    source_key: str
    source_name: str
    source_home_url: str
    query_name: str
    matched_name: str = ""
    english_names: List[str] = field(default_factory=list)
    evidence_url: str = ""
    status: str = "ERROR"  # OK | NOT_FOUND | NO_ENGLISH_NAME | ERROR
    error_message: str = ""
    accessed_date: str = ""  # YYYY-MM-DD (UTC)

    def display_names(self) -> str:
        if self.status in {"ERROR", "NOT_FOUND"}:
            return "확인불가"
        if not self.english_names:
            return "없음"
        return "; ".join(self.english_names)

    def reference_scientific_name(self) -> str:
        # Prefer matched full name (possibly with authorship), fallback to query
        return (self.matched_name or self.query_name).strip()
