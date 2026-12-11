from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.formatters.markdown import render_summary
from src.sources import SOURCE_SPECS
from src.utils import normalize_name, utc_today


def run(query_name: str):
    query_name = normalize_name(query_name)
    if not query_name:
        raise ValueError("scientific_name is required")

    results = []
    for spec in SOURCE_SPECS:
        try:
            result = spec.fetch(query_name)
        except Exception as e:
            # Defensive fallback; individual sources should already catch errors.
            from src.models import SourceResult

            result = SourceResult(
                source_key=spec.key,
                source_name=spec.name,
                source_home_url=spec.home_url,
                query_name=query_name,
                accessed_date=utc_today(),
                evidence_url=spec.home_url,
                status="ERROR",
                error_message=str(e),
            )
        # Ensure required fields are populated
        if not result.accessed_date:
            result.accessed_date = utc_today()
        if not result.query_name:
            result.query_name = query_name
        if not result.source_name:
            result.source_name = spec.name
        if not result.source_home_url:
            result.source_home_url = spec.home_url
        if not result.evidence_url:
            result.evidence_url = spec.home_url
        results.append(result)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lookup English/common/vernacular names for a plant scientific name.")
    parser.add_argument("--name", required=True, help="Scientific name (e.g., 'Panax ginseng')")
    parser.add_argument("--summary", default="", help="Path to write markdown summary (e.g., $GITHUB_STEP_SUMMARY)")
    args = parser.parse_args(argv)

    query_name = normalize_name(args.name)
    accessed_date = utc_today()
    results = run(query_name)
    summary = render_summary(query_name=query_name, accessed_date=accessed_date, results=results)

    # Always print to stdout for logs
    print(summary)

    # Optionally append to summary file (GitHub Actions step summary)
    if args.summary:
        summary_path = Path(args.summary)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        with summary_path.open("a", encoding="utf-8") as f:
            f.write(summary)
            if not summary.endswith("\n"):
                f.write("\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
