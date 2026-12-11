from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List

from src.models import SourceResult
from src.sources import gbif, inaturalist, itis, kpni, mpns, ncbi_taxonomy, usda


@dataclass(frozen=True)
class SourceSpec:
    key: str
    name: str
    home_url: str
    fetch: Callable[[str], SourceResult]


# Output order is fixed by user requirement.
SOURCE_SPECS: List[SourceSpec] = [
    SourceSpec("kpni", "국가표준식물목록 (KPNI)", "https://www.nature.go.kr/kpni/index.do", kpni.fetch),
    SourceSpec("gbif", "GBIF", "https://www.gbif.org/", gbif.fetch),
    SourceSpec("mpns", "MPNS", "https://mpns.science.kew.org/mpns-portal/", mpns.fetch),
    SourceSpec("itis", "ITIS", "https://www.itis.gov/", itis.fetch),
    SourceSpec("usda", "USDA Plants Database", "https://plants.sc.egov.usda.gov/", usda.fetch),
    SourceSpec("ncbi", "NCBI Taxonomy Browser", "https://www.ncbi.nlm.nih.gov/datasets/taxonomy/browser/", ncbi_taxonomy.fetch),
    SourceSpec("inat", "iNaturalist", "https://www.inaturalist.org/taxa", inaturalist.fetch),
]
