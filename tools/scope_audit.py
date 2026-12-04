from __future__ import annotations

import argparse
import collections
import hashlib
import json
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from build_gaokao_review import HIGH_SCHOOL_PATH, SOURCE_BASE, parse_xlsx_rows
from build_review import (
    JUNIOR_URL,
    PDF_URL,
    ROOT,
    fetch,
    normalize,
    parse_junior,
    parse_numbered_vocabulary_pdf,
)


JUNIOR_PATH = "2.中考/初中英语大纲词汇.xlsx"
CET6_URL = "https://static.beingfine.cn/pdf/bbdc_CET6CHSG_uY5C.pdf"
CET6_SHA256 = "6e1aaceccd394dba98d8406fac131bb0f8dddc541b381d0830f5c2b3514b0ecd"
CET6_EXPECTED_ENTRIES = 5301
SCOPE_VERSION = "vocab-scope-20261205-v3"
EXPECTED_COUNTS = {
    "juniorBase": 1541,
    "cet4Unique": 5048,
    "juniorMatched": 1431,
    "highIncremental": 2212,
    "cet4Only": 1985,
    "highMissingCet4": 646,
    "juniorMissingCet4": 110,
    "highMissingAndJunior": 66,
    "cet6Entries": 5301,
    "cet6Unique": 5296,
    "cet6Cet4Overlap": 4107,
    "cet6HighOverlap": 2714,
    "cet6JuniorOverlap": 1305,
    "cet6UnionOverlap": 4204,
    "cet6Incremental": 1092,
    "highStageCumulative": 3753,
    "cet4StageCumulative": 5738,
    "cet6StageCumulative": 6830,
    "fourLayerTotal": 6830,
}
FORBIDDEN_MAIN_ENTRY_TOTALS = (2675, 2858)


@dataclass
class Scope:
    cet4_rows: list[tuple[int, str]]
    junior_words: list[str]
    junior_rows: list[tuple[int, str]]
    high_rows: list[tuple[int, str]]
    pdf_meta: dict
    cet6_rows: list[tuple[int, str]]
    cet6_meta: dict
    junior_groups: collections.OrderedDict[str, dict]
    cet4_groups: collections.OrderedDict[str, dict]
    cet6_groups: collections.OrderedDict[str, dict]
    junior_set: set[str]
    high_set: set[str]
    junior_matched: collections.OrderedDict[str, dict]
    high_incremental: collections.OrderedDict[str, dict]
    cet4_only: collections.OrderedDict[str, dict]
    high_missing_cet4: collections.OrderedDict[str, dict]
    junior_missing_cet4: set[str]
    high_missing_and_junior: set[str]
    cet6_cet4_overlap: set[str]
    cet6_high_overlap: set[str]
    cet6_junior_overlap: set[str]
    cet6_union_overlap: set[str]
    cet6_incremental: collections.OrderedDict[str, dict]
    source_sha256: dict[str, str]


def make_groups(rows: list[tuple[int, str]], prefix: str = "") -> collections.OrderedDict[str, dict]:
    grouped: collections.OrderedDict[str, dict] = collections.OrderedDict()
    for source_number, word in rows:
        key = normalize(word)
        group = grouped.setdefault(
            key,
            {
                "key": key,
                "display": word,
                "variants": [],
                "numbers": [],
            },
        )
        group["numbers"].append(f"{prefix}{source_number}")
        if word not in group["variants"]:
            group["variants"].append(word)
    for group in grouped.values():
        group["display"] = " / ".join(group["variants"])
    return grouped


def load_scope() -> Scope:
    high_url = SOURCE_BASE + urllib.parse.quote(HIGH_SCHOOL_PATH)
    junior_workbook_url = SOURCE_BASE + urllib.parse.quote(JUNIOR_PATH)

    pdf_bytes = fetch(PDF_URL)
    junior_bytes = fetch(JUNIOR_URL)
    junior_workbook_bytes = fetch(junior_workbook_url)
    high_bytes = fetch(high_url)
    cet6_bytes = fetch(CET6_URL)

    cet4_rows, pdf_meta = parse_numbered_vocabulary_pdf(
        pdf_bytes,
        expected_total=5050,
    )
    junior_words = parse_junior(junior_bytes)
    junior_rows = parse_xlsx_rows(junior_workbook_bytes)
    high_rows = parse_xlsx_rows(high_bytes)
    cet6_rows, cet6_meta = parse_numbered_vocabulary_pdf(
        cet6_bytes,
        expected_total=CET6_EXPECTED_ENTRIES,
    )

    junior_groups = make_groups(junior_rows, "J")
    cet4_groups = make_groups(cet4_rows, "C")
    cet6_groups = make_groups(cet6_rows, "6-")
    high_groups = make_groups(high_rows, "H")
    junior_set = {normalize(word) for word in junior_words} | {
        normalize(word) for _, word in junior_rows
    }
    high_set = set(high_groups)

    junior_matched = collections.OrderedDict(
        (key, group) for key, group in cet4_groups.items() if key in junior_set
    )
    high_incremental = collections.OrderedDict(
        (key, group) for key, group in high_groups.items() if key not in junior_set
    )
    cet4_only = collections.OrderedDict(
        (key, group)
        for key, group in cet4_groups.items()
        if key not in junior_set and key not in high_set
    )
    high_missing_cet4 = collections.OrderedDict(
        (key, group) for key, group in high_groups.items() if key not in cet4_groups
    )
    junior_missing_cet4 = junior_set - set(cet4_groups)
    high_missing_and_junior = set(high_missing_cet4) & junior_set
    cet6_keys = set(cet6_groups)
    cet4_keys = set(cet4_groups)
    cet6_cet4_overlap = cet6_keys & cet4_keys
    cet6_high_overlap = cet6_keys & high_set
    cet6_junior_overlap = cet6_keys & junior_set
    cet6_union_overlap = cet6_keys & (cet4_keys | high_set | junior_set)
    cet6_incremental = collections.OrderedDict(
        (key, group) for key, group in cet6_groups.items() if key not in cet6_union_overlap
    )

    return Scope(
        cet4_rows=cet4_rows,
        junior_words=junior_words,
        junior_rows=junior_rows,
        high_rows=high_rows,
        pdf_meta=pdf_meta,
        cet6_rows=cet6_rows,
        cet6_meta=cet6_meta,
        junior_groups=junior_groups,
        cet4_groups=cet4_groups,
        cet6_groups=cet6_groups,
        junior_set=junior_set,
        high_set=high_set,
        junior_matched=junior_matched,
        high_incremental=high_incremental,
        cet4_only=cet4_only,
        high_missing_cet4=high_missing_cet4,
        junior_missing_cet4=junior_missing_cet4,
        high_missing_and_junior=high_missing_and_junior,
        cet6_cet4_overlap=cet6_cet4_overlap,
        cet6_high_overlap=cet6_high_overlap,
        cet6_junior_overlap=cet6_junior_overlap,
        cet6_union_overlap=cet6_union_overlap,
        cet6_incremental=cet6_incremental,
        source_sha256={
            "cet4Pdf": hashlib.sha256(pdf_bytes).hexdigest(),
            "juniorVocabulary": hashlib.sha256(junior_bytes).hexdigest(),
            "juniorVocabularyWorkbook": hashlib.sha256(
                junior_workbook_bytes
            ).hexdigest(),
            "highSchoolVocabulary": hashlib.sha256(high_bytes).hexdigest(),
            "cet6Pdf": hashlib.sha256(cet6_bytes).hexdigest(),
        },
    )


def build_report(scope: Scope) -> dict:
    high_url = SOURCE_BASE + urllib.parse.quote(HIGH_SCHOOL_PATH)
    junior_workbook_url = SOURCE_BASE + urllib.parse.quote(JUNIOR_PATH)
    junior_base = len(scope.junior_groups)
    high_stage_cumulative = junior_base + len(scope.high_incremental)
    cet4_stage_cumulative = high_stage_cumulative + len(scope.cet4_only)
    cet6_stage_cumulative = cet4_stage_cumulative + len(scope.cet6_incremental)
    counts = {
        "juniorBase": junior_base,
        "cet4Unique": len(scope.cet4_groups),
        "juniorMatched": len(scope.junior_matched),
        "highIncremental": len(scope.high_incremental),
        "cet4Only": len(scope.cet4_only),
        "highMissingCet4": len(scope.high_missing_cet4),
        "juniorMissingCet4": len(scope.junior_missing_cet4),
        "highMissingAndJunior": len(scope.high_missing_and_junior),
        "cet6Entries": len(scope.cet6_rows),
        "cet6Unique": len(scope.cet6_groups),
        "cet6Cet4Overlap": len(scope.cet6_cet4_overlap),
        "cet6HighOverlap": len(scope.cet6_high_overlap),
        "cet6JuniorOverlap": len(scope.cet6_junior_overlap),
        "cet6UnionOverlap": len(scope.cet6_union_overlap),
        "cet6Incremental": len(scope.cet6_incremental),
        "highStageCumulative": high_stage_cumulative,
        "cet4StageCumulative": cet4_stage_cumulative,
        "cet6StageCumulative": cet6_stage_cumulative,
        "fourLayerTotal": cet6_stage_cumulative,
    }
    if counts != EXPECTED_COUNTS:
        raise ValueError(
            "Vocabulary scope contract failed: "
            f"expected {EXPECTED_COUNTS}, got {counts}"
        )
    if set(counts.values()) & set(FORBIDDEN_MAIN_ENTRY_TOTALS):
        raise ValueError(
            "Forbidden aggregate totals leaked into a canonical scope count: "
            f"{counts}"
        )
    if scope.source_sha256["cet6Pdf"] != CET6_SHA256:
        raise ValueError(
            "CET6 source hash mismatch: "
            f"expected {CET6_SHA256}, got {scope.source_sha256['cet6Pdf']}"
        )
    if scope.junior_set != set(scope.junior_groups):
        raise ValueError("Junior base groups do not match the normalized junior set")

    return {
        "version": SCOPE_VERSION,
        "generatedAt": datetime.now(timezone.utc)
        .astimezone()
        .isoformat(timespec="seconds"),
        "normalization": "trim, lowercase, collapse whitespace, normalize curly apostrophes",
        "sources": {
            "cet4Pdf": {
                "url": PDF_URL,
                "entries": len(scope.cet4_rows),
                "uniqueWords": len(scope.cet4_groups),
                "sha256": scope.source_sha256["cet4Pdf"],
                "metadata": scope.pdf_meta,
            },
            "juniorVocabulary": {
                "url": JUNIOR_URL,
                "entries": len(scope.junior_words),
                "uniqueWords": len(scope.junior_set),
                "sha256": scope.source_sha256["juniorVocabulary"],
            },
            "juniorVocabularyWorkbook": {
                "url": junior_workbook_url,
                "entries": len(scope.junior_rows),
                "sha256": scope.source_sha256["juniorVocabularyWorkbook"],
            },
            "highSchoolVocabulary": {
                "url": high_url,
                "entries": len(scope.high_rows),
                "uniqueWords": len(scope.high_set),
                "sha256": scope.source_sha256["highSchoolVocabulary"],
            },
            "cet6Pdf": {
                "url": CET6_URL,
                "entries": len(scope.cet6_rows),
                "uniqueWords": len(scope.cet6_groups),
                "sha256": scope.source_sha256["cet6Pdf"],
                "metadata": scope.cet6_meta,
            },
        },
        "counts": counts,
        "forbiddenMainEntryTotals": list(FORBIDDEN_MAIN_ENTRY_TOTALS),
        "auditLists": {
            "juniorMissingCet4": sorted(scope.junior_missing_cet4),
            "highMissingCet4": [
                scope.high_missing_cet4[key]["display"]
                for key in sorted(scope.high_missing_cet4)
            ],
            "highMissingAndJunior": sorted(scope.high_missing_and_junior),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recalculate and assert all fixed vocabulary-review scopes."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "scope_audit.json",
        help="JSON audit path (default: scope_audit.json)",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Validate the fixed counts without writing the JSON file.",
    )
    args = parser.parse_args()

    report = build_report(load_scope())
    if not args.check_only:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    print(
        json.dumps(
            {
                "status": "PASS",
                "counts": report["counts"],
                "auditLists": {
                    name: len(words)
                    for name, words in report["auditLists"].items()
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
