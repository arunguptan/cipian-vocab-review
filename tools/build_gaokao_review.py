from __future__ import annotations

import collections
import hashlib
import io
import json
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import openpyxl

from build_review import ROOT, fetch, normalize, render_html, sha256


HIGH_SCHOOL_PATH = "2.高考/高考英语大纲词汇表.xlsx"
JUNIOR_PATH = "2.中考/初中英语大纲词汇.xlsx"
SOURCE_BASE = "https://raw.githubusercontent.com/lilinji/English/main/"
DATASET_VERSION = "gaokao-review-20261204-v1"
OUTPUT_DIR = ROOT / "gaokao"


def parse_xlsx_rows(data: bytes) -> list[tuple[int, str]]:
    workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheet = workbook.worksheets[0]
    rows: list[tuple[int, str]] = []
    for row_number, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        word = str(row[0]).strip() if row[0] else ""
        if word:
            rows.append((row_number, word))
    if not rows:
        raise ValueError("Vocabulary workbook is empty")
    return rows


def build_groups(
    high_school_rows: list[tuple[int, str]], junior_rows: list[tuple[int, str]]
) -> tuple[list[dict], list[dict], int]:
    junior_set = {normalize(word) for _, word in junior_rows}
    grouped: collections.OrderedDict[str, dict] = collections.OrderedDict()
    excluded_rows = 0

    for row_number, word in high_school_rows:
        key = normalize(word)
        if key in junior_set:
            excluded_rows += 1
            continue
        group = grouped.setdefault(
            key,
            {
                "key": key,
                "display": word,
                "variants": [],
                "numbers": [],
            },
        )
        group["numbers"].append(row_number)
        if word not in group["variants"]:
            group["variants"].append(word)

    review_words: list[dict] = []
    duplicates: list[dict] = []
    for group in grouped.values():
        group["display"] = " / ".join(group["variants"])
        review_words.append(group)
        if len(group["numbers"]) > 1:
            duplicates.append(group)

    return review_words, duplicates, excluded_rows


def main() -> None:
    high_url = SOURCE_BASE + urllib.parse.quote(HIGH_SCHOOL_PATH)
    junior_url = SOURCE_BASE + urllib.parse.quote(JUNIOR_PATH)
    high_bytes = fetch(high_url)
    junior_bytes = fetch(junior_url)
    high_rows = parse_xlsx_rows(high_bytes)
    junior_rows = parse_xlsx_rows(junior_bytes)
    review_words, duplicates, excluded_rows = build_groups(high_rows, junior_rows)
    dataset_hash = hashlib.sha256(
        json.dumps(
            review_words,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    manifest = {
        "version": DATASET_VERSION,
        "generatedAt": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "sources": {
            "highSchool": {
                "url": high_url,
                "upstream": "https://github.com/lilinji/English",
                "license": "CC BY-NC-SA 4.0",
                "sha256": sha256(high_bytes),
                "bytes": len(high_bytes),
                "entries": len(high_rows),
            },
            "juniorVocabulary": {
                "url": junior_url,
                "upstream": "https://github.com/lilinji/English",
                "license": "CC BY-NC-SA 4.0",
                "sha256": sha256(junior_bytes),
                "bytes": len(junior_bytes),
                "entries": len(junior_rows),
            },
        },
        "excludedJuniorOverlapRows": excluded_rows,
        "remainingHighSchoolRows": len(high_rows) - excluded_rows,
        "uniqueReviewWords": len(review_words),
        "groupedDuplicates": duplicates,
        "datasetSha256": dataset_hash,
    }

    detail_paragraphs = [
        f"高考英语大纲词汇表共 {len(high_rows)} 个词目；初中大纲词表 {len(junior_rows)} 行。"
        f"按单词小写、压缩空格后精确匹配，剔除 {excluded_rows} 个初中重叠词目，"
        f"剩余 {len(high_rows) - excluded_rows} 个词目，合并重复拼写后显示 {len(review_words)} 项。",
        "高亮只代表“不熟或模糊、加入后续复习”，不会修改原始词表。",
    ]
    page_html = render_html(
        review_words=review_words,
        pdf_meta={"title": "高考英语大纲词汇表", "entries": len(high_rows)},
        junior_total=len(junior_rows),
        matched_entries=len(high_rows),
        dataset_hash=dataset_hash,
        dataset_version=DATASET_VERSION,
        page_title="高考词汇摸底",
        page_kind="高考",
        page_meta=(
            f"{len(high_rows)} 个高考大纲词目 · 去掉初中重叠后 "
            f"{len(review_words)} 个 · 点词立即保存"
        ),
        rule_text="点一下 = 不熟/模糊，加入复习；再点取消",
        grid_label="高考词汇摸底列表",
        storage_namespace="cipian-gaokao-review:",
        search_placeholder="搜单词或词表行号",
        export_header="word\tsource_numbers\tstatus",
        export_status="uncertain",
        export_prefix="gaokao_uncertain",
        detail_paragraphs=detail_paragraphs,
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "index.html").write_text(page_html, encoding="utf-8", newline="\n")
    (OUTPUT_DIR / "review_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(
        json.dumps(
            {
                "status": "OK",
                "highSchoolEntries": len(high_rows),
                "juniorOverlapExcluded": excluded_rows,
                "remainingRows": len(high_rows) - excluded_rows,
                "uniqueReviewWords": len(review_words),
                "duplicates": len(duplicates),
                "datasetSha256": dataset_hash,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
