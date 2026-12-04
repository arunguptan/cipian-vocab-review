from __future__ import annotations

import argparse
import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "screenshots"
PAGES = [
    ("zhongkao", "/", "中考基础摸底", 1431, "中考"),
    ("gaokao", "/gaokao/", "高考增量摸底", 2212, "高考"),
    ("cet4", "/cet4/", "四级增量摸底", 1985, "四级"),
    (
        "gaokao-missing-cet4",
        "/gaokao-missing-cet4/",
        "高考未见于四级摸底",
        646,
        "高考未见于四级",
    ),
    ("cet6", "/cet6/", "六级增量摸底", 1092, "六级"),
]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report", default=str(ROOT / "review_smoke_report.json")
    )
    args = parser.parse_args()
    report_path = Path(args.report).resolve()
    SHOTS.mkdir(exist_ok=True)

    handler = functools.partial(QuietHandler, directory=str(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    failures: list[str] = []
    console_errors: list[str] = []
    page_errors: list[str] = []
    checks: list[dict] = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 390, "height": 844})
            page = context.new_page()
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )
            page.on("pageerror", lambda error: page_errors.append(str(error)))

            for slug, path, title, count, badge in PAGES:
                page.goto(base_url + path, wait_until="networkidle")
                page.wait_for_selector(".word", timeout=8000)
                state = page.evaluate(
                    """() => {
                      const first = document.querySelector('.word');
                      return {
                        title: document.title,
                        heading: document.querySelector('h1')?.textContent || '',
                        badge: document.querySelector('.exam-badge')?.dataset.exam || '',
                        count: document.querySelectorAll('.word').length,
                        theme: document.documentElement.dataset.theme || '',
                        overflow: document.documentElement.scrollWidth - window.innerWidth,
                        backHref: document.querySelector('.back-home')?.href || '',
                        firstKey: first?.dataset.key || '',
                        firstPressed: first?.getAttribute('aria-pressed') || ''
                      };
                    }"""
                )
                if state["title"] != title:
                    failures.append(f"{slug}: title={state['title']}")
                if state["heading"] != title:
                    failures.append(f"{slug}: heading={state['heading']}")
                if state["badge"] != badge:
                    failures.append(f"{slug}: badge={state['badge']}")
                if state["count"] != count:
                    failures.append(f"{slug}: count={state['count']}")
                if state["theme"] != "mono":
                    failures.append(f"{slug}: default theme={state['theme']}")
                if state["overflow"] > 1:
                    failures.append(f"{slug}: horizontal overflow={state['overflow']}")
                if not state["backHref"].endswith("/cipian/#vocab"):
                    failures.append(f"{slug}: back href={state['backHref']}")

                page.locator("#search").fill(state["firstKey"])
                page.wait_for_timeout(120)
                search_state = page.evaluate(
                    """query => {
                      const visible = [...document.querySelectorAll('.word:not(.hidden)')];
                      return {
                        count: visible.length,
                        allMatch: visible.every(
                          word => word.dataset.search.includes(query)
                        )
                      };
                    }""",
                    state["firstKey"],
                )
                if (
                    search_state["count"] < 1
                    or search_state["count"] >= count
                    or not search_state["allMatch"]
                ):
                    failures.append(
                        f"{slug}: search state={search_state} "
                        f"for {state['firstKey']}"
                    )
                page.locator("#search").fill("")
                page.wait_for_timeout(120)
                if page.locator(".word:not(.hidden)").count() != count:
                    failures.append(f"{slug}: search clear did not restore all words")

                page.locator(".word").first.click()
                page.wait_for_timeout(80)
                pressed = page.evaluate(
                    """() => ({
                      pressed: document.querySelector('.word')?.getAttribute('aria-pressed'),
                      saved: Object.keys(localStorage).some(
                        key => key.startsWith('cipian-') && localStorage.getItem(key)?.includes(
                          document.querySelector('.word')?.dataset.key
                        )
                      )
                    })"""
                )
                if pressed["pressed"] != "true" or not pressed["saved"]:
                    failures.append(f"{slug}: immediate save={pressed}")
                page.reload(wait_until="networkidle")
                persisted = page.locator(".word").first.get_attribute("aria-pressed")
                if persisted != "true":
                    failures.append(f"{slug}: highlight did not persist")
                page.locator(".word").first.click()
                page.wait_for_timeout(50)

                page.locator("#theme-toggle").click()
                if page.locator("html").get_attribute("data-theme") != "warm":
                    failures.append(f"{slug}: warm theme toggle failed")
                page.locator("#theme-toggle").click()
                if page.locator("html").get_attribute("data-theme") != "mono":
                    failures.append(f"{slug}: mono theme toggle failed")

                screenshot = SHOTS / f"mobile-review-{slug}.png"
                page.screenshot(path=str(screenshot), full_page=False)
                checks.append(
                    {
                        **state,
                        "path": path,
                        "screenshot": str(screenshot),
                        "persisted": persisted == "true",
                    }
                )

            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    failures.extend(f"console error: {error}" for error in console_errors)
    failures.extend(f"page error: {error}" for error in page_errors)
    report = {
        "status": "PASS" if not failures else "FAIL",
        "viewport": "390x844",
        "pages": checks,
        "failures": failures,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
