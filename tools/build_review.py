from __future__ import annotations

import collections
import hashlib
import html
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import fitz
import openpyxl
import requests


ROOT = Path(__file__).resolve().parents[1]
PDF_URL = "https://static.beingfine.cn/pdf/bbdc_118518321_20261204170825.pdf"
JUNIOR_URL = (
    "https://raw.githubusercontent.com/C3H3-AI/vocab-wordbank/main/"
    "sources/lilinji/%E5%88%9D%E4%B8%AD%E8%8B%B1%E8%AF%AD%E5%A4%A7%E7%BA%B2%E8%AF%8D%E6%B1%87.xlsx"
)
DATASET_VERSION = "junior-review-20261204-v1"
CIPIAN_HOME_URL = "https://arunguptan.github.io/cipian/#vocab"


def normalize(word: str) -> str:
    return re.sub(r"\s+", " ", word.strip().lower().replace("’", "'"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(url: str) -> bytes:
    response = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Codex vocabulary review)"},
        timeout=90,
    )
    response.raise_for_status()
    return response.content


def parse_numbered_vocabulary_pdf(
    pdf_bytes: bytes,
    *,
    expected_total: int,
    words_per_page: int = 20,
) -> tuple[list[tuple[int, str]], dict]:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    rows: list[tuple[int, str]] = []

    for page_index in range(doc.page_count):
        text = doc[page_index].get_text("text")
        header = "Word\nMeaning"
        first = text.find(header)
        second = text.find(header, first + len(header)) if first >= 0 else -1
        chunk = (
            text[first + len(header) : second]
            if first >= 0 and second > first
            else text[first + len(header) :]
            if first >= 0
            else ""
        )
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        start = page_index * words_per_page + 1
        end = min(page_index * words_per_page + words_per_page, expected_total)
        found: dict[int, str] = {}

        for line_index, line in enumerate(lines):
            match = re.match(r"^(\d+)\s+(.+)$", line)
            if match and start <= int(match.group(1)) <= end:
                found[int(match.group(1))] = match.group(2).strip()
                continue

            if line.isdigit() and start <= int(line) <= end and line_index + 1 < len(lines):
                next_line = lines[line_index + 1].strip()
                if not next_line.startswith("Word") and not next_line.isdigit():
                    found[int(line)] = next_line

        for number in range(start, end + 1):
            if number not in found:
                raise ValueError(f"PDF word #{number} was not parsed")
            rows.append((number, found[number]))

    if len(rows) != expected_total:
        raise ValueError(f"Expected {expected_total} PDF words, got {len(rows)}")

    metadata = {
        "title": doc.metadata.get("title", ""),
        "author": doc.metadata.get("author", ""),
        "pages": doc.page_count,
        "entries": len(rows),
    }
    return rows, metadata


def parse_pdf(pdf_bytes: bytes) -> tuple[list[tuple[int, str]], dict]:
    return parse_numbered_vocabulary_pdf(pdf_bytes, expected_total=5050)


def parse_junior_rows(xlsx_bytes: bytes) -> list[tuple[int, str]]:
    workbook = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    sheet = workbook["Sheet1"]
    rows: list[tuple[int, str]] = []
    for row_number, row in enumerate(
        sheet.iter_rows(min_row=2, values_only=True),
        start=2,
    ):
        word = (row[0] or "").strip()
        if word:
            rows.append((row_number, word))
    if not rows:
        raise ValueError("Junior vocabulary list is empty")
    return rows


def parse_junior(xlsx_bytes: bytes) -> list[str]:
    return [word for _, word in parse_junior_rows(xlsx_bytes)]


def build_source_groups(
    rows: list[tuple[int, str]],
    prefix: str,
) -> tuple[list[dict], list[dict]]:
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

    review_words: list[dict] = []
    duplicates: list[dict] = []
    for group in grouped.values():
        group["display"] = " / ".join(group["variants"])
        review_words.append(group)
        if len(group["numbers"]) > 1:
            duplicates.append(group)
    return review_words, duplicates


def build_groups(
    pdf_rows: list[tuple[int, str]], junior_words: list[str]
) -> tuple[list[dict], list[dict]]:
    junior_set = {normalize(word) for word in junior_words}
    grouped: collections.OrderedDict[str, dict] = collections.OrderedDict()

    for number, word in pdf_rows:
        key = normalize(word)
        if key not in junior_set:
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
        group["numbers"].append(number)
        if word not in group["variants"]:
            group["variants"].append(word)

    review_words: list[dict] = []
    duplicates: list[dict] = []
    for group in grouped.values():
        group["display"] = " / ".join(group["variants"])
        review_words.append(group)
        if len(group["numbers"]) > 1:
            duplicates.append(group)

    return review_words, duplicates


def render_html(
    review_words: list[dict],
    pdf_meta: dict,
    junior_total: int,
    matched_entries: int,
    dataset_hash: str,
    *,
    dataset_version: str = DATASET_VERSION,
    page_title: str = "中考基础摸底",
    page_kind: str = "中考",
    page_meta: str | None = None,
    rule_text: str = "点一下 = 稍生词，先别删；再点取消",
    grid_label: str = "中考基础摸底列表",
    storage_namespace: str = "cipian-junior-review:",
    search_placeholder: str = "搜单词或 PDF 编号",
    number_label: str = "PDF 编号",
    export_header: str = "word\tpdf_numbers\tdecision",
    export_status: str = "keep",
    export_prefix: str = "junior_exclusions_keep",
    detail_paragraphs: list[str] | None = None,
) -> str:
    payload = json.dumps(review_words, ensure_ascii=False, separators=(",", ":"))
    generated_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    safe_payload = payload.replace("</", "<\\/")
    page_meta = page_meta or (
        f"{matched_entries} 个 PDF 候选词目 · {len(review_words)} 个唯一拼写 · 点词立即保存"
    )
    if detail_paragraphs is None:
        detail_paragraphs = [
            f"PDF《{pdf_meta['title']}》共 {pdf_meta['entries']} 个词目；"
            f"初中大纲词表 {junior_total} 行。按单词小写、压缩空格后精确匹配，"
            f"命中 {matched_entries} 个 PDF 词目，合并重复拼写后显示 {len(review_words)} 项。"
            "高亮只代表“稍生词、建议先保留”，不会修改原始 PDF。"
        ]
    detail_html = "\n".join(
        f"      <p>{html.escape(paragraph)}</p>" for paragraph in detail_paragraphs
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="color-scheme" content="light">
  <meta name="theme-color" content="#ffffff">
  <meta name="robots" content="noindex,nofollow,noarchive">
  <title>{html.escape(page_title)}</title>
  <script>
    (() => {{
      document.documentElement.classList.toggle(
        "is-embedded",
        new URLSearchParams(location.search).get("embed") === "1"
      );
      try {{
        const saved = localStorage.getItem("cipian-review-theme");
        const theme = saved === "warm" ? "warm" : "mono";
        document.documentElement.dataset.theme = theme;
        document.querySelector('meta[name="theme-color"]').content =
          theme === "mono" ? "#ffffff" : "#f4f1e8";
      }} catch (_) {{
        document.documentElement.dataset.theme = "mono";
      }}
    }})();
  </script>
  <style>
    :root,
    [data-theme="mono"] {{
      --paper: #ffffff;
      --panel: rgba(255, 255, 255, .97);
      --ink: #111111;
      --muted: #666666;
      --line: #d7d7d7;
      --accent: #111111;
      --accent-soft: #f0f0f0;
      --grid-line: rgba(0, 0, 0, .018);
      --filter-bg: #f1f1f1;
      --filter-active: #ffffff;
      --search-bg: #ffffff;
      --word-bg: #ffffff;
      --notice-bg: #f5f5f5;
      --notice-ink: #222222;
      --marker: #ffe36d;
      --marker-deep: #dbb900;
      --danger: #a44738;
    }}
    [data-theme="warm"] {{
      --paper: #f6f3ea;
      --panel: rgba(250, 248, 241, .96);
      --ink: #202722;
      --muted: #727970;
      --line: #d8d3c6;
      --accent: #315f50;
      --accent-soft: #dce8df;
      --grid-line: rgba(49, 95, 80, .025);
      --filter-bg: #e9e5da;
      --filter-active: #ffffff;
      --search-bg: #fffdf8;
      --word-bg: rgba(255, 253, 247, .76);
      --notice-bg: #fff9d8;
      --notice-ink: #5f5314;
      --marker: #ffe36d;
      --marker-deep: #dbb900;
      --danger: #a44738;
    }}
    * {{ box-sizing: border-box; }}
    html {{ -webkit-text-size-adjust: 100%; }}
    body {{
      margin: 0;
      background:
        linear-gradient(var(--grid-line) 1px, transparent 1px),
        var(--paper);
      background-size: 100% 28px;
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
        "Hiragino Sans GB", sans-serif;
      font-size: 13px;
    }}
    button, input {{ font: inherit; }}
    button {{ -webkit-tap-highlight-color: transparent; }}
    .page-head {{
      padding: calc(12px + env(safe-area-inset-top)) 12px 7px;
    }}
    .context-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .back-home {{
      display: inline-flex;
      align-items: center;
      min-height: 27px;
      padding: 4px 9px;
      color: var(--ink);
      border: 1px solid var(--line);
      border-radius: 999px;
      background: var(--filter-active);
      font-size: 11px;
      font-weight: 700;
      text-decoration: none;
    }}
    .back-home:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }}
    html.is-embedded .back-home {{ display: none; }}
    html.is-embedded .context-row {{
      justify-content: flex-end;
      margin-bottom: 4px;
    }}
    .exam-badge {{
      display: inline-flex;
      align-items: center;
      min-height: 25px;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 10px;
      font-weight: 800;
      letter-spacing: .1em;
    }}
    .exam-badge[data-exam="高考"] {{
      color: #244b64;
      background: #e2edf2;
    }}
    .exam-badge[data-exam="中考"] {{
      color: #874b34;
      background: #f4dfd5;
    }}
    .exam-badge[data-exam="合并"] {{
      color: #45514d;
      background: #e7ebe7;
    }}
    .exam-badge[data-exam="四级"] {{
      color: #4f5638;
      background: #eef0df;
    }}
    .exam-badge[data-exam="六级"] {{
      color: #315b57;
      background: #e1efec;
    }}
    .exam-badge[data-exam="高考未见于四级"] {{
      color: #5d3b62;
      background: #f0e4f1;
    }}
    .head-row {{
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    h1 {{
      flex: 1;
      margin: 0;
      font-size: 19px;
      line-height: 1.1;
      letter-spacing: -.02em;
    }}
    .export {{
      border: 1px solid var(--accent);
      border-radius: 999px;
      background: var(--accent);
      color: #fff;
      padding: 7px 11px;
      font-size: 11px;
      font-weight: 700;
      white-space: nowrap;
      cursor: pointer;
    }}
    .theme-toggle {{
      flex: 0 0 auto;
      min-width: 43px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: var(--filter-active);
      color: var(--ink);
      padding: 7px 8px;
      font-size: 11px;
      font-weight: 700;
      white-space: nowrap;
      cursor: pointer;
    }}
    .meta {{
      margin: 5px 0 0;
      color: var(--muted);
      font-size: 11px;
      line-height: 1.35;
    }}
    .rule {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      margin-top: 7px;
      padding: 4px 8px 4px 5px;
      border-radius: 7px;
      background: var(--notice-bg);
      color: var(--notice-ink);
      font-size: 11px;
      font-weight: 650;
    }}
    .rule-swatch {{
      width: 20px;
      height: 12px;
      border-radius: 2px;
      background: linear-gradient(180deg, transparent 28%, var(--marker) 28% 85%, transparent 85%);
      transform: rotate(-2deg);
    }}
    .toolbar {{
      position: sticky;
      top: 0;
      z-index: 20;
      padding: 7px 8px 8px;
      background: var(--panel);
      border-top: 1px solid rgba(216, 211, 198, .72);
      border-bottom: 1px solid var(--line);
      box-shadow: 0 5px 18px rgba(42, 52, 45, .07);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
    }}
    .filters {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 4px;
      padding: 3px;
      border-radius: 9px;
      background: var(--filter-bg);
    }}
    .filter {{
      min-height: 30px;
      border: 0;
      border-radius: 7px;
      background: transparent;
      color: #5c625b;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
    }}
    .filter[aria-selected="true"] {{
      background: var(--filter-active);
      color: var(--ink);
      box-shadow: 0 1px 5px rgba(33, 42, 36, .12);
    }}
    .search-row {{
      display: flex;
      align-items: center;
      gap: 6px;
      margin-top: 6px;
    }}
    .search-wrap {{
      position: relative;
      flex: 1;
      min-width: 0;
    }}
    #search {{
      width: 100%;
      height: 31px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--search-bg);
      color: var(--ink);
      outline: none;
      padding: 0 32px 0 9px;
      font-size: 12px;
    }}
    #search:focus {{
      border-color: var(--accent);
      box-shadow: 0 0 0 2px rgba(49, 95, 80, .12);
    }}
    #clear-search {{
      position: absolute;
      top: 3px;
      right: 3px;
      width: 25px;
      height: 25px;
      border: 0;
      border-radius: 6px;
      background: transparent;
      color: var(--muted);
      font-size: 17px;
      cursor: pointer;
      visibility: hidden;
    }}
    #clear-search.visible {{ visibility: visible; }}
    #save-state {{
      flex: 0 0 auto;
      min-width: 82px;
      color: var(--muted);
      font-size: 10px;
      text-align: right;
      font-variant-numeric: tabular-nums;
    }}
    #save-state.saved {{ color: var(--accent); }}
    #save-state.error {{ color: var(--danger); }}
    .summary {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      padding: 6px 2px 0;
      color: var(--muted);
      font-size: 10px;
    }}
    #visible-count {{ font-weight: 700; color: #495049; }}
    #grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 4px;
      margin: 0;
      padding: 7px 7px calc(24px + env(safe-area-inset-bottom));
      list-style: none;
    }}
    .word {{
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      min-width: 0;
      min-height: 32px;
      padding: 4px 3px;
      border: 1px solid var(--line);
      border-radius: 5px;
      background: var(--word-bg);
      color: var(--ink);
      font-size: clamp(10px, 3.05vw, 12.5px);
      line-height: 1.05;
      letter-spacing: -.012em;
      text-align: center;
      overflow-wrap: anywhere;
      cursor: pointer;
      touch-action: manipulation;
      user-select: none;
      -webkit-user-select: none;
    }}
    .word:active {{ transform: scale(.97); }}
    .word[aria-pressed="true"] {{
      border-color: var(--marker-deep);
      background:
        linear-gradient(177deg, transparent 13%, rgba(255, 227, 109, .94) 13% 88%, transparent 88%),
        #fffdf5;
      color: #211e0a;
      font-weight: 750;
      box-shadow: 0 1px 0 rgba(120, 91, 0, .16);
    }}
    .word[aria-pressed="true"]::after {{
      content: "";
      position: absolute;
      top: 3px;
      right: 3px;
      width: 4px;
      height: 4px;
      border-radius: 50%;
      background: #b99200;
    }}
    .word.hidden {{ display: none; }}
    .tailnote {{
      margin: 0 8px calc(26px + env(safe-area-inset-bottom));
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--word-bg);
      color: var(--muted);
      font-size: 10px;
    }}
    .tailnote summary {{
      padding: 8px 10px;
      cursor: pointer;
      font-weight: 700;
      color: #555b55;
    }}
    .tailnote p {{
      margin: 0;
      padding: 0 10px 9px;
      line-height: 1.55;
    }}
    #toast {{
      position: fixed;
      left: 50%;
      bottom: calc(18px + env(safe-area-inset-bottom));
      z-index: 40;
      max-width: calc(100vw - 30px);
      transform: translate(-50%, 14px);
      padding: 8px 12px;
      border-radius: 999px;
      background: rgba(31, 39, 34, .92);
      color: #fff;
      font-size: 11px;
      opacity: 0;
      pointer-events: none;
      transition: opacity 140ms ease, transform 140ms ease;
      white-space: nowrap;
    }}
    #toast.show {{ opacity: 1; transform: translate(-50%, 0); }}
    @media (min-width: 620px) {{
      .page-head, .toolbar {{ padding-left: 16px; padding-right: 16px; }}
      h1 {{ font-size: 22px; }}
      #grid {{
        grid-template-columns: repeat(auto-fill, minmax(104px, 1fr));
        gap: 5px;
        padding-left: 14px;
        padding-right: 14px;
      }}
      .word {{ min-height: 34px; font-size: 12px; }}
    }}
    @media (max-width: 350px) {{
      h1 {{ font-size: 16px; }}
      .word {{ font-size: 9.5px; min-height: 30px; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      * {{ scroll-behavior: auto; }}
      #toast {{ transition: none; }}
    }}
  </style>
</head>
<body>
  <header class="page-head">
    <div class="context-row">
      <a class="back-home" href="{html.escape(CIPIAN_HOME_URL)}" aria-label="返回词篇词库">← 词篇</a>
      <span class="exam-badge" data-exam="{html.escape(page_kind)}">{html.escape(page_kind)}</span>
    </div>
    <div class="head-row">
      <h1>{html.escape(page_title)}</h1>
      <button class="theme-toggle" id="theme-toggle" type="button" aria-label="切换主题">白底</button>
      <button class="export" id="export" type="button">导出高亮</button>
    </div>
    <p class="meta">{html.escape(page_meta)}</p>
    <div class="rule" aria-label="使用说明">
      <span class="rule-swatch" aria-hidden="true"></span>
      <span>{html.escape(rule_text)}</span>
    </div>
  </header>

  <section class="toolbar" aria-label="筛选和搜索">
    <div class="filters" role="tablist" aria-label="词条筛选">
      <button class="filter" type="button" role="tab" aria-selected="true" data-filter="all">全部 <span data-count="all"></span></button>
      <button class="filter" type="button" role="tab" aria-selected="false" data-filter="marked">已高亮 <span data-count="marked"></span></button>
      <button class="filter" type="button" role="tab" aria-selected="false" data-filter="unmarked">未标记 <span data-count="unmarked"></span></button>
    </div>
    <div class="search-row">
      <div class="search-wrap">
        <input id="search" type="search" inputmode="search" autocomplete="off" spellcheck="false" placeholder="{html.escape(search_placeholder)}">
        <button id="clear-search" type="button" aria-label="清空搜索">×</button>
      </div>
      <output id="save-state" aria-live="polite">本机保存</output>
    </div>
    <div class="summary">
      <span id="visible-count"></span>
      <span>黄色高亮已实时写入本机</span>
    </div>
  </section>

  <main id="grid" aria-label="{html.escape(grid_label)}"></main>

  <details class="tailnote">
    <summary>数据口径与来源</summary>
{detail_html}
    <p>
      数据版本：{html.escape(dataset_version)}<br>
      生成时间：{html.escape(generated_at)}<br>
      数据 SHA-256：{dataset_hash}
    </p>
  </details>

  <div id="toast" role="status" aria-live="polite"></div>

  <script>
    const DATASET_VERSION = {json.dumps(dataset_version)};
    const THEME_KEY = "cipian-review-theme";
    const WORDS = {safe_payload};
    const STORAGE_KEY = {json.dumps(storage_namespace)} + DATASET_VERSION;
    const grid = document.getElementById("grid");
    const searchInput = document.getElementById("search");
    const clearSearch = document.getElementById("clear-search");
    const saveState = document.getElementById("save-state");
    const visibleCount = document.getElementById("visible-count");
    const exportButton = document.getElementById("export");
    const themeToggle = document.getElementById("theme-toggle");
    const themeColor = document.querySelector('meta[name="theme-color"]');
    const toast = document.getElementById("toast");
    const filterButtons = [...document.querySelectorAll(".filter")];
    const wordByKey = new Map(WORDS.map((item) => [item.key, item]));
    let activeFilter = "all";
    let marked = new Set(loadMarked());
    let toastTimer;

    function loadMarked() {{
      try {{
        const raw = localStorage.getItem(STORAGE_KEY);
        if (!raw) return [];
        const parsed = JSON.parse(raw);
        if (!Array.isArray(parsed)) return [];
        return parsed.filter((key) => wordByKey.has(key));
      }} catch (_) {{
        return [];
      }}
    }}

    function applyTheme(theme, persist = false) {{
      const resolved = theme === "warm" ? "warm" : "mono";
      document.documentElement.dataset.theme = resolved;
      themeToggle.textContent = resolved === "mono" ? "白底" : "纸色";
      themeToggle.setAttribute(
        "aria-label",
        resolved === "mono" ? "当前白底黑字，切换到暖纸色" : "当前暖纸色，切换到白底黑字"
      );
      themeToggle.title = themeToggle.getAttribute("aria-label");
      themeColor.content = resolved === "mono" ? "#ffffff" : "#f4f1e8";
      if (persist) {{
        try {{
          localStorage.setItem(THEME_KEY, resolved);
        }} catch (_) {{}}
      }}
    }}

    function saveMarked(showFeedback = true) {{
      try {{
        localStorage.setItem(STORAGE_KEY, JSON.stringify([...marked]));
        saveState.textContent = "已保存 " + new Date().toLocaleTimeString("zh-CN", {{
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false
        }});
        saveState.className = "saved";
      }} catch (_) {{
        saveState.textContent = "保存失败";
        saveState.className = "error";
        if (showFeedback) showToast("本机存储不可用，请勿关闭页面");
      }}
    }}

    function render() {{
      const fragment = document.createDocumentFragment();
      for (const item of WORDS) {{
        const button = document.createElement("button");
        button.type = "button";
        button.className = "word";
        button.dataset.key = item.key;
        button.dataset.search = (item.display + " " + item.numbers.join(" ") + " " + (item.scope || "")).toLowerCase();
        button.textContent = item.display;
        button.title = {json.dumps(number_label + " ")} + item.numbers.join(", ");
        if (item.scope) button.title += " · " + item.scope;
        const isMarked = marked.has(item.key);
        button.setAttribute("aria-pressed", String(isMarked));
        button.setAttribute("aria-label", item.display + (isMarked ? "，已高亮" : "，未高亮"));
        fragment.appendChild(button);
      }}
      grid.replaceChildren(fragment);
      updateCounts();
      applyFilter();
      saveMarked(false);
    }}

    function updateCounts() {{
      const counts = {{
        all: WORDS.length,
        marked: marked.size,
        unmarked: WORDS.length - marked.size
      }};
      for (const [name, count] of Object.entries(counts)) {{
        document.querySelector(`[data-count="${{name}}"]`).textContent = count;
      }}
    }}

    function applyFilter() {{
      const query = searchInput.value.trim().toLowerCase();
      clearSearch.classList.toggle("visible", Boolean(query));
      let visible = 0;
      for (const button of grid.children) {{
        const isMarked = marked.has(button.dataset.key);
        const matchesFilter =
          activeFilter === "all" ||
          (activeFilter === "marked" && isMarked) ||
          (activeFilter === "unmarked" && !isMarked);
        const matchesSearch = !query || button.dataset.search.includes(query);
        const shouldShow = matchesFilter && matchesSearch;
        button.classList.toggle("hidden", !shouldShow);
        if (shouldShow) visible += 1;
      }}
      visibleCount.textContent = "当前显示 " + visible + " 个";
    }}

    function toggleWord(button) {{
      const key = button.dataset.key;
      if (!wordByKey.has(key)) return;
      if (marked.has(key)) {{
        marked.delete(key);
        button.setAttribute("aria-pressed", "false");
        button.setAttribute("aria-label", wordByKey.get(key).display + "，未高亮");
      }} else {{
        marked.add(key);
        button.setAttribute("aria-pressed", "true");
        button.setAttribute("aria-label", wordByKey.get(key).display + "，已高亮");
      }}
      saveMarked();
      updateCounts();
      applyFilter();
      if (navigator.vibrate) navigator.vibrate(8);
    }}

    function exportMarked() {{
      if (marked.size === 0) {{
        showToast("还没有高亮词");
        return;
      }}
      const lines = [{json.dumps(export_header)}];
      for (const item of WORDS) {{
        if (marked.has(item.key)) {{
          lines.push(item.display + "\\t" + item.numbers.join(",") + "\\t" + {json.dumps(export_status)});
        }}
      }}
      const blob = new Blob([lines.join("\\n") + "\\n"], {{ type: "text/tab-separated-values;charset=utf-8" }});
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = {json.dumps(export_prefix + "_")} + new Date().toISOString().slice(0, 10) + ".tsv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      showToast("已导出 " + marked.size + " 个高亮词");
    }}

    function showToast(message) {{
      clearTimeout(toastTimer);
      toast.textContent = message;
      toast.classList.add("show");
      toastTimer = setTimeout(() => toast.classList.remove("show"), 1800);
    }}

    grid.addEventListener("click", (event) => {{
      const button = event.target.closest(".word");
      if (button) toggleWord(button);
    }});

    filterButtons.forEach((button) => {{
      button.addEventListener("click", () => {{
        activeFilter = button.dataset.filter;
        filterButtons.forEach((entry) => {{
          entry.setAttribute("aria-selected", String(entry === button));
        }});
        applyFilter();
      }});
    }});

    let searchFrame = 0;
    searchInput.addEventListener("input", () => {{
      cancelAnimationFrame(searchFrame);
      searchFrame = requestAnimationFrame(applyFilter);
    }});

    clearSearch.addEventListener("click", () => {{
      searchInput.value = "";
      searchInput.focus();
      applyFilter();
    }});

    exportButton.addEventListener("click", exportMarked);
    themeToggle.addEventListener("click", () => {{
      const next = document.documentElement.dataset.theme === "warm" ? "mono" : "warm";
      applyTheme(next, true);
    }});

    window.addEventListener("pageshow", () => {{
      marked = new Set(loadMarked());
      for (const button of grid.children) {{
        const isMarked = marked.has(button.dataset.key);
        button.setAttribute("aria-pressed", String(isMarked));
      }}
      updateCounts();
      applyFilter();
    }});

    applyTheme(document.documentElement.dataset.theme);
    render();
  </script>
</body>
</html>
"""


def main() -> None:
    junior_bytes = fetch(JUNIOR_URL)
    junior_rows = parse_junior_rows(junior_bytes)
    review_words, duplicates = build_source_groups(junior_rows, "J")
    if len(review_words) != 1541:
        raise ValueError(
            f"Expected 1541 unique junior-base words, got {len(review_words)}"
        )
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
            "juniorVocabulary": {
                "url": JUNIOR_URL,
                "upstream": "https://github.com/lilinji/English",
                "license": "CC BY-NC-SA 4.0",
                "sha256": sha256(junior_bytes),
                "bytes": len(junior_bytes),
                "entries": len(junior_rows),
                "uniqueWords": len(review_words),
            },
        },
        "layerCounts": {
            "juniorBase": 1541,
            "highIncremental": 2212,
            "cet4Incremental": 1985,
            "cet6Incremental": 1092,
        },
        "cumulativeCounts": {
            "highStage": 3753,
            "cet4Stage": 5738,
            "cet6Stage": 6830,
        },
        "fourLayerTotal": 6830,
        "uniqueReviewWords": len(review_words),
        "groupedDuplicates": duplicates,
        "datasetSha256": dataset_hash,
    }

    (ROOT / "index.html").write_text(
        render_html(
            review_words=review_words,
            pdf_meta={"title": "初中英语大纲词汇", "entries": len(junior_rows)},
            junior_total=len(junior_rows),
            matched_entries=len(junior_rows),
            dataset_hash=dataset_hash,
            page_title="中考基础摸底",
            page_kind="中考",
            page_meta="1541 个唯一词 · 四层互斥累计的起点 · 点词立即保存",
            rule_text="点一下 = 不熟/模糊，加入复习；再点取消",
            grid_label="中考基础摸底列表",
            search_placeholder="搜中考单词或词表行号",
            number_label="中考编号",
            export_header="word\tsource_numbers\tstatus",
            export_status="uncertain",
            export_prefix="junior_base_uncertain",
            detail_paragraphs=[
                "初中英语大纲词表共 1544 个词目，按固定归一化规则合并重复拼写后为 "
                "1541 个唯一词。",
                "四个互斥增量桶为中考基础 1541、高考增量 2212、四级增量 1985、"
                "六级增量 1092；四层合计 6830。",
                "累计覆盖：高考阶段 3753，四级阶段 5738，六级阶段 6830。",
                "四级原书 5048、六级原表 5296 和高考未见于四级 646 都是来源或交叉视图，"
                "不能再次加到 6830 上。",
                "高亮只代表“不熟或模糊、加入后续复习”，不会修改原始词表。",
            ],
        ),
        encoding="utf-8",
        newline="\n",
    )
    (ROOT / "review_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(
        json.dumps(
            {
                "status": "OK",
                "juniorEntries": len(junior_rows),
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
