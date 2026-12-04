from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def page_words(html: str) -> list[dict]:
    match = re.search(r"const WORDS = (.*?);\n\s+const STORAGE_KEY", html, re.S)
    if not match:
        raise AssertionError("WORDS payload not found")
    return json.loads(match.group(1))


class GeneratedReviewPagesTest(unittest.TestCase):
    def assert_page(
        self,
        relative_path: str,
        *,
        title: str,
        badge: str,
        count: int,
        storage_prefix: str,
    ) -> None:
        html = (ROOT / relative_path).read_text(encoding="utf-8")
        words = page_words(html)
        self.assertEqual(len(words), count, relative_path)
        self.assertIn(f"<title>{title}</title>", html)
        self.assertIn(f'data-exam="{badge}"', html)
        self.assertIn(f"<h1>{title}</h1>", html)
        self.assertIn('href="https://emberbeacon60.github.io/cipian/#vocab"', html)
        self.assertIn(f'"{storage_prefix}" + DATASET_VERSION', html)
        self.assertEqual(len({word["key"] for word in words}), count)

    def test_four_pages_have_fixed_titles_and_counts(self) -> None:
        self.assert_page(
            "index.html",
            title="中考基础摸底",
            badge="中考",
            count=1431,
            storage_prefix="cipian-junior-review:",
        )
        self.assert_page(
            "gaokao/index.html",
            title="高考增量摸底",
            badge="高考",
            count=2212,
            storage_prefix="cipian-gaokao-review:",
        )
        self.assert_page(
            "cet4/index.html",
            title="四级增量摸底",
            badge="四级",
            count=1985,
            storage_prefix="cipian-cet4-review:",
        )
        self.assert_page(
            "gaokao-missing-cet4/index.html",
            title="高考未见于四级摸底",
            badge="高考未见于四级",
            count=646,
            storage_prefix="cipian-gaokao-missing-cet4-review:",
        )

    def test_old_combined_page_is_not_deployed(self) -> None:
        self.assertFalse((ROOT / "combined" / "index.html").exists())

    def test_manifests_match_page_counts(self) -> None:
        manifests = {
            "index.html": ROOT / "review_manifest.json",
            "gaokao/index.html": ROOT / "gaokao" / "review_manifest.json",
            "cet4/index.html": ROOT / "cet4" / "review_manifest.json",
            "gaokao-missing-cet4/index.html": (
                ROOT / "gaokao-missing-cet4" / "review_manifest.json"
            ),
        }
        for page, manifest_path in manifests.items():
            html = (ROOT / page).read_text(encoding="utf-8")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(
                manifest["uniqueReviewWords"],
                len(page_words(html)),
                page,
            )


if __name__ == "__main__":
    unittest.main()
