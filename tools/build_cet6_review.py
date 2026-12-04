from __future__ import annotations

import json
from datetime import datetime, timezone

from build_cet4_review import dataset_hash
from build_review import ROOT, render_html
from scope_audit import FORBIDDEN_MAIN_ENTRY_TOTALS, SCOPE_VERSION, build_report, load_scope


CET6_DATASET_VERSION = "cet6-incremental-review-20261205-v1"
CET6_OUTPUT_DIR = ROOT / "cet6"


def main() -> None:
    scope = load_scope()
    report = build_report(scope)
    words = list(scope.cet6_incremental.values())

    if len(words) != 1092:
        raise ValueError(f"Expected 1092 CET6 incremental words, got {len(words)}")

    page_hash = dataset_hash(words)
    manifest = {
        "version": CET6_DATASET_VERSION,
        "scopeVersion": SCOPE_VERSION,
        "generatedAt": datetime.now(timezone.utc)
        .astimezone()
        .isoformat(timespec="seconds"),
        "counts": report["counts"],
        "forbiddenMainEntryTotals": list(FORBIDDEN_MAIN_ENTRY_TOTALS),
        "source": report["sources"]["cet6Pdf"],
        "uniqueReviewWords": len(words),
        "datasetSha256": page_hash,
    }

    page_html = render_html(
        review_words=words,
        pdf_meta={"title": "六级词汇闪过", "entries": len(scope.cet6_rows)},
        junior_total=0,
        matched_entries=len(scope.cet6_rows),
        dataset_hash=page_hash,
        dataset_version=CET6_DATASET_VERSION,
        page_title="六级增量摸底",
        page_kind="六级",
        page_meta=(
            "1092 个六级增量词 · 已按四级、高考、中考词表并集精确去重 · "
            "点词立即保存"
        ),
        rule_text="点一下 = 不熟/模糊，加入复习；再点取消",
        grid_label="六级增量摸底列表",
        storage_namespace="cipian-cet6-review:",
        search_placeholder="搜六级单词或来源编号",
        number_label="六级编号",
        export_header="word\tsource_numbers\tstatus",
        export_status="uncertain",
        export_prefix="cet6_incremental_uncertain",
        detail_paragraphs=[
            "六级 PDF 共 5301 个词目，按固定归一化规则合并重复拼写后为 "
            "5296 个唯一词。",
            "六级与四级精确匹配 4107 个，与高考匹配 2714 个，与中考匹配 1305 个；"
            "三套词表并集命中 4204 个。",
            "5296 个六级唯一词扣除三套词表并集 4204 个后，本页只显示 "
            "1092 个六级增量词。",
            "四层互斥累计口径下，六级阶段累计覆盖 6830 = 中考基础 1541 + "
            "高考增量 2212 + 四级增量 1985 + 六级增量 1092。",
            "全程只按现有 normalize 精确匹配，不做词形还原或 stemming；"
            "例如不同词形仍按不同拼写处理。",
            "高亮只代表“不熟或模糊、加入后续复习”，不会修改原始 PDF。",
        ],
    )

    CET6_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (CET6_OUTPUT_DIR / "index.html").write_text(
        page_html,
        encoding="utf-8",
        newline="\n",
    )
    (CET6_OUTPUT_DIR / "review_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(
        json.dumps(
            {
                "status": "OK",
                "entries": len(scope.cet6_rows),
                "uniqueWords": len(scope.cet6_groups),
                "incrementalWords": len(words),
                "datasetSha256": page_hash,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
