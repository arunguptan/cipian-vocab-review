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
        self.assertIn('href="https://arunguptan.github.io/cipian/#vocab"', html)
        self.assertNotIn('emberbeacon60.github.io', html)
        self.assertIn(f'"{storage_prefix}" + DATASET_VERSION', html)
        self.assertEqual(len({word["key"] for word in words}), count)

    def test_four_pages_have_fixed_titles_and_counts(self) -> None:
        self.assert_page(
            "index.html",
            title="中考基础摸底",
            badge="中考",
            count=1541,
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
            "cet6/index.html",
            title="六级增量摸底",
            badge="六级",
            count=1092,
            storage_prefix="cipian-cet6-review:",
        )

    def test_cet4_explanation_is_unambiguous_and_dataset_is_unchanged(self) -> None:
        html = (ROOT / "cet4" / "index.html").read_text(encoding="utf-8")
        self.assertIn(
            "四级增量 1985 = 四级去重 5048 - 中考重叠 1431 - "
            "高考增量与四级重叠 1632",
            html,
        )
        self.assertIn(
            "高考增量 2212 中，1632 个出现在四级，580 个未出现在四级。",
            html,
        )
        self.assertIn(
            "四级阶段累计覆盖 5738 = 中考基础 1541 + "
            "高考增量 2212 + 四级增量 1985",
            html,
        )
        manifest = json.loads(
            (ROOT / "cet4" / "review_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["version"], "cet4-incremental-review-20261204-v1")
        self.assertEqual(manifest["uniqueReviewWords"], 1985)
        self.assertEqual(
            manifest["datasetSha256"],
            "7b0712a3902bb22299fa0b97e223786097d2c735277ba1f1d80d59605a3f4bfc",
        )

    def test_cet6_explains_the_6830_four_layer_total(self) -> None:
        html = (ROOT / "cet6" / "index.html").read_text(encoding="utf-8")
        self.assertIn(
            "六级阶段累计覆盖 6830 = 中考基础 1541 + 高考增量 2212 + "
            "四级增量 1985 + 六级增量 1092",
            html,
        )

    def test_redundant_review_pages_are_not_deployed(self) -> None:
        self.assertFalse((ROOT / "combined" / "index.html").exists())
        self.assertFalse((ROOT / "gaokao-missing-cet4" / "index.html").exists())

    def test_pages_support_embedded_pwa_mode(self) -> None:
        for page in (
            "index.html",
            "gaokao/index.html",
            "cet4/index.html",
            "cet6/index.html",
        ):
            html = (ROOT / page).read_text(encoding="utf-8")
            self.assertIn(
                'new URLSearchParams(location.search).get("embed") === "1"',
                html,
                page,
            )
            self.assertIn('html.is-embedded .back-home', html, page)

    def test_manifests_match_page_counts(self) -> None:
        manifests = {
            "index.html": ROOT / "review_manifest.json",
            "gaokao/index.html": ROOT / "gaokao" / "review_manifest.json",
            "cet4/index.html": ROOT / "cet4" / "review_manifest.json",
            "cet6/index.html": ROOT / "cet6" / "review_manifest.json",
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
