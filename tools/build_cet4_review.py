from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from build_review import ROOT, render_html
from scope_audit import FORBIDDEN_MAIN_ENTRY_TOTALS, SCOPE_VERSION, build_report, load_scope


CET4_DATASET_VERSION = "cet4-incremental-review-20261204-v1"
CET4_OUTPUT_DIR = ROOT / "cet4"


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

    if len(cet4_words) != 1985:
        raise ValueError(f"Expected 1985 CET4-only words, got {len(cet4_words)}")

    cet4_hash = write_page(
        CET4_OUTPUT_DIR,
        words=cet4_words,
        page_title="四级增量摸底",
        page_kind="四级",
        page_meta=(
            "四级增量 1985 = 四级去重 5048 - 中考重叠 1431 - "
            "高考增量与四级重叠 1632 · "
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
            "四级增量 1985 = 四级去重 5048 - 中考重叠 1431 - "
            "高考增量与四级重叠 1632。",
            "高考增量 2212 中，1632 个出现在四级，580 个未出现在四级。",
            "四层互斥累计口径下，四级阶段累计覆盖 5738 = 中考基础 1541 + "
            "高考增量 2212 + 四级增量 1985；5048 是原书去重视图，不是累计层。",
            "646 个高考未见于四级词是 66 个中考层词与 580 个高考增量层词的交叉审计视图，"
            "不再单独建页，也不能重复计入四层。",
            "高亮只代表“不熟或模糊、加入后续复习”，不会修改原始 PDF 或 XLSX。",
        ],
        report=report,
        source_key="cet4Pdf",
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
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
