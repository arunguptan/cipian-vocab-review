from __future__ import annotations

import collections
import csv
import hashlib
import json
import urllib.parse
from datetime import datetime, timezone

from build_gaokao_review import HIGH_SCHOOL_PATH, SOURCE_BASE, parse_xlsx_rows
from build_review import (
    JUNIOR_URL,
    PDF_URL,
    ROOT,
    fetch,
    normalize,
    parse_junior,
    parse_pdf,
    render_html,
    sha256,
)


DATASET_VERSION = "combined-review-20261204-v1"
JUNIOR_PATH = "2.中考/初中英语大纲词汇.xlsx"
UNCERTAIN_TSV = ROOT / "data" / "gaokao_uncertain_2026-12-04.tsv"
OUTPUT_DIR = ROOT / "combined"
KEEP_WORDS = {
    "article",
    "pronounce",
    "blouse",
    "scissors",
    "awful",
    "interview",
    "communication",
    "refrigerator",
    "dialogue",
    "treasure",
    "rubbish",
    "trousers",
    "glove",
    "instrument",
    "instruction",
    "biscuit",
    "shell",
    "discovery",
    "palace",
}


def make_groups(rows: list[tuple[int, str]], prefix: str) -> collections.OrderedDict[str, dict]:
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


def read_uncertain_words() -> set[str]:
    with UNCERTAIN_TSV.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    words = {normalize(row["word"]) for row in rows if row.get("word")}
    if not words:
        raise ValueError("Uncertain vocabulary TSV is empty")
    return words


def main() -> None:
    high_url = SOURCE_BASE + urllib.parse.quote(HIGH_SCHOOL_PATH)
    junior_vocab_url = SOURCE_BASE + urllib.parse.quote(JUNIOR_PATH)
    pdf_bytes = fetch(PDF_URL)
    junior_bytes = fetch(JUNIOR_URL)
    high_bytes = fetch(high_url)
    junior_vocab_bytes = fetch(junior_vocab_url)
    uncertain_bytes = UNCERTAIN_TSV.read_bytes()

    pdf_rows, pdf_meta = parse_pdf(pdf_bytes)
    junior_words = parse_junior(junior_bytes)
    junior_vocab_rows = parse_xlsx_rows(junior_vocab_bytes)
    high_rows = parse_xlsx_rows(high_bytes)

    junior_set = {normalize(word) for word in junior_words}
    keep_set = {normalize(word) for word in KEEP_WORDS}
    high_incremental_rows = [
        (number, word) for number, word in high_rows if normalize(word) not in junior_set
    ]
    high_incremental_set = {normalize(word) for _, word in high_incremental_rows}
    uncertain_set = read_uncertain_words()
    known_set = high_incremental_set - uncertain_set

    cet4_groups = make_groups(pdf_rows, "C")
    high_groups = make_groups(high_incremental_rows, "H")

    final_groups: collections.OrderedDict[str, dict] = collections.OrderedDict()
    for key, group in cet4_groups.items():
        if key in junior_set and key not in keep_set:
            continue
        if key in known_set:
            continue
        final_groups[key] = {
            **group,
            "variants": list(group["variants"]),
            "numbers": list(group["numbers"]),
        }

    cet4_retained = len(final_groups)
    uncertain_existing = len(uncertain_set & set(final_groups))
    uncertain_added = 0

    for key, group in high_groups.items():
        if key not in uncertain_set:
            continue
        if key in final_groups:
            final_groups[key]["numbers"].extend(group["numbers"])
            continue
        final_groups[key] = {
            **group,
            "variants": list(group["variants"]),
            "numbers": list(group["numbers"]),
        }
        uncertain_added += 1

    review_words = list(final_groups.values())
    if len(review_words) != cet4_retained + uncertain_added:
        raise ValueError("Final combined vocabulary count does not reconcile")

    cet4_unique = set(cet4_groups)
    junior_overlap = cet4_unique & junior_set
    junior_removed = len(junior_overlap - keep_set)
    known_overlap_removed = len(cet4_unique & known_set)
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
            "cet4Pdf": {
                "url": PDF_URL,
                "sha256": sha256(pdf_bytes),
                "entries": len(pdf_rows),
                "uniqueWords": len(cet4_unique),
                "metadata": pdf_meta,
            },
            "juniorVocabulary": {
                "url": JUNIOR_URL,
                "sha256": sha256(junior_bytes),
                "entries": len(junior_words),
                "normalizedUnique": len(junior_set),
            },
            "juniorVocabularyWorkbook": {
                "url": junior_vocab_url,
                "sha256": sha256(junior_vocab_bytes),
                "entries": len(junior_vocab_rows),
            },
            "highSchoolVocabulary": {
                "url": high_url,
                "sha256": sha256(high_bytes),
                "entries": len(high_rows),
                "incrementalUnique": len(high_incremental_set),
            },
            "gaokaoUncertain": {
                "file": UNCERTAIN_TSV.name,
                "sha256": sha256(uncertain_bytes),
                "entries": len(uncertain_set),
            },
        },
        "calculation": {
            "cet4UniqueWords": len(cet4_unique),
            "juniorMatchedUnique": len(junior_overlap),
            "userKeepWords": len(keep_set),
            "juniorRemovedUnique": junior_removed,
            "highSchoolKnownUnique": len(known_set),
            "highSchoolKnownOverlapRemovedFromCet4": known_overlap_removed,
            "cet4RemainingUnique": cet4_retained,
            "highSchoolUncertainExistingInCet4": uncertain_existing,
            "highSchoolUncertainNewlyAdded": uncertain_added,
            "finalUniqueWords": len(review_words),
        },
        "datasetSha256": dataset_hash,
    }

    detail_paragraphs = [
        f"四级 PDF 共 {len(pdf_rows)} 个词目、去重后 {len(cet4_unique)} 个唯一拼写。"
        f"整词删除 {junior_removed} 个初中词，保留指定 {len(KEEP_WORDS)} 个词；"
        f"再删除高考 1357 个已认识词中与四级重合的 {known_overlap_removed} 个，"
        f"四级余量 {cet4_retained} 个。",
        f"并入高考 855 个不熟词：其中 {uncertain_existing} 个已在四级余量中，"
        f"新增 {uncertain_added} 个。最终 {len(review_words)} 个唯一拼写。",
        "本页用于合并后清单复核，不代表对原四级 PDF 或高考词表做了修改。",
    ]

    page_html = render_html(
        review_words=review_words,
        pdf_meta={"title": pdf_meta["title"], "entries": len(pdf_rows)},
        junior_total=len(junior_words),
        matched_entries=len(pdf_rows),
        dataset_hash=dataset_hash,
        dataset_version=DATASET_VERSION,
        page_title="四级 + 高考合并词汇",
        page_kind="合并",
        page_meta=(
            f"{len(review_words)} 个唯一词 · 四级余量 {cet4_retained} · "
            f"高考新增 {uncertain_added} · 点词立即保存"
        ),
        rule_text="点一下 = 不熟/模糊，加入复习；再点取消",
        grid_label="合并后词汇清单",
        storage_namespace="cipian-combined-review:",
        search_placeholder="搜单词或来源编号",
        number_label="来源编号",
        export_header="word\tsource_numbers\tstatus",
        export_status="uncertain",
        export_prefix="combined_uncertain",
        detail_paragraphs=detail_paragraphs,
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "index.html").write_text(page_html, encoding="utf-8", newline="\n")
    (OUTPUT_DIR / "review_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(json.dumps({"status": "OK", **manifest["calculation"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
