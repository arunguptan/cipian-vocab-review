from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from build_review import ROOT, render_html
from scope_audit import FORBIDDEN_MAIN_ENTRY_TOTALS, SCOPE_VERSION, build_report, load_scope


CET4_DATASET_VERSION = "cet4-incremental-review-20261204-v1"
HIGH_MISSING_DATASET_VERSION = "gaokao-missing-cet4-review-20261204-v1"
CET4_OUTPUT_DIR = ROOT / "cet4"
HIGH_MISSING_OUTPUT_DIR = ROOT / "gaokao-missing-cet4"


def dataset_hash(words: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps(
            words,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def write_page(
    output_dir: Path,
    *,
    words: list[dict],
    page_title: str,
    page_kind: str,
    page_meta: str,
    grid_label: str,
    storage_namespace: str,
    search_placeholder: str,
    number_label: str,
    export_prefix: str,
    dataset_version: str,
    detail_paragraphs: list[str],
    report: dict,
    source_key: str,
) -> str:
    page_hash = dataset_hash(words)
    manifest = {
        "version": dataset_version,
        "scopeVersion": SCOPE_VERSION,
        "generatedAt": datetime.now(timezone.utc)
        .astimezone()
        .isoformat(timespec="seconds"),
        "counts": report["counts"],
        "forbiddenMainEntryTotals": list(FORBIDDEN_MAIN_ENTRY_TOTALS),
        "source": report["sources"][source_key],
        "uniqueReviewWords": len(words),
        "datasetSha256": page_hash,
    }

    page_html = render_html(
        review_words=words,
        pdf_meta={"title": "2026四级词汇闪过", "entries": 5050},
        junior_total=1544,
        matched_entries=len(words),
        dataset_hash=page_hash,
        dataset_version=dataset_version,
        page_title=page_title,
        page_kind=page_kind,
        page_meta=page_meta,
        rule_text="点一下 = 不熟/模糊，加入复习；再点取消",
        grid_label=grid_label,
        storage_namespace=storage_namespace,
        search_placeholder=search_placeholder,
        number_label=number_label,
        export_header="word\tsource_numbers\tstatus",
        export_status="uncertain",
        export_prefix=export_prefix,
        detail_paragraphs=detail_paragraphs,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "index.html").write_text(page_html, encoding="utf-8", newline="\n")
    (output_dir / "review_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return page_hash


def main() -> None:
    scope = load_scope()
    report = build_report(scope)
    cet4_words = list(scope.cet4_only.values())
    high_missing_words = list(scope.high_missing_cet4.values())

    if len(cet4_words) != 1985:
        raise ValueError(f"Expected 1985 CET4-only words, got {len(cet4_words)}")
    if len(high_missing_words) != 646:
        raise ValueError(
            f"Expected 646 high-school words missing CET4, got {len(high_missing_words)}"
        )
    if len(scope.high_missing_and_junior) != 66:
        raise ValueError(
            "Expected 66 high-school/CET4 gaps that also occur in junior vocabulary"
        )

    cet4_hash = write_page(
        CET4_OUTPUT_DIR,
        words=cet4_words,
        page_title="四级增量摸底",
        page_kind="四级",
        page_meta=(
            "四级 5048 = 中考重叠 1431 + 高考增量重叠 1632 + 四级独有 1985 · "
            "点词立即保存"
        ),
        grid_label="四级增量摸底列表",
        storage_namespace="cipian-cet4-review:",
        search_placeholder="搜四级单词或来源编号",
        number_label="四级编号",
        export_prefix="cet4_incremental_uncertain",
        dataset_version=CET4_DATASET_VERSION,
        detail_paragraphs=[
            "四级 PDF 共 5050 个词目，按固定归一化规则合并重复拼写后为 5048 个唯一词。",
            "四级 5048 = 中考重叠 1431 + 高考增量重叠 1632 + 四级独有 1985。",
            "高考增量 2212 中，1632 个出现在四级，580 个未出现在四级。",
            "四层互斥累计口径下，四级阶段累计覆盖 5738 = 中考基础 1541 + "
            "高考增量 2212 + 四级增量 1985；5048 是原书去重视图，不是累计层。",
            "本页不包含 110 个中考未见于四级词、646 个高考未见于四级词，也不使用 2675 "
            "或 2858 作为页面总数。",
            "高亮只代表“不熟或模糊、加入后续复习”，不会修改原始 PDF 或 XLSX。",
        ],
        report=report,
        source_key="cet4Pdf",
    )
    high_missing_hash = write_page(
        HIGH_MISSING_OUTPUT_DIR,
        words=high_missing_words,
        page_title="高考未见于四级摸底",
        page_kind="高考未见于四级",
        page_meta=(
            "646 个高考大纲词未见于四级闪过 · 保留 66 个中考重叠词 · 点词立即保存"
        ),
        grid_label="高考未见于四级摸底列表",
        storage_namespace="cipian-gaokao-missing-cet4-review:",
        search_placeholder="搜高考单词、行号或来源",
        number_label="高考行号",
        export_prefix="gaokao_missing_cet4_uncertain",
        dataset_version=HIGH_MISSING_DATASET_VERSION,
        detail_paragraphs=[
            "高考英语大纲词汇表共 3709 个词目，合并重复拼写后为 3628 个唯一词。",
            "其中 646 个唯一词未见于四级闪过。646 个词中有 66 个同时属于中考大纲，"
            "本页全部保留，不能缩成 580。",
            "中考未见于四级的 110 个词只做审计，不进入本页；本页也不使用 690 并集、"
            "2675 或 2858 作为总数。",
            "高亮只代表“不熟或模糊、加入后续复习”，不会修改原始词表。",
        ],
        report=report,
        source_key="highSchoolVocabulary",
    )

    print(
        json.dumps(
            {
                "status": "OK",
                "counts": report["counts"],
                "pages": {
                    "cet4": {
                        "words": len(cet4_words),
                        "datasetSha256": cet4_hash,
                    },
                    "gaokaoMissingCet4": {
                        "words": len(high_missing_words),
                        "datasetSha256": high_missing_hash,
                    },
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
