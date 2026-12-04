from __future__ import annotations

import sys
import unittest
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from scope_audit import EXPECTED_COUNTS, load_scope  # noqa: E402


class ScopeAuditContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load_scope()

    def test_fixed_counts_match_contract(self) -> None:
        self.assertEqual(
            {
                "juniorBase": len(self.scope.junior_groups),
                "cet4Unique": len(self.scope.cet4_groups),
                "juniorMatched": len(self.scope.junior_matched),
                "highIncremental": len(self.scope.high_incremental),
                "cet4Only": len(self.scope.cet4_only),
                "highMissingCet4": len(self.scope.high_missing_cet4),
                "juniorMissingCet4": len(self.scope.junior_missing_cet4),
                "highMissingAndJunior": len(
                    self.scope.high_missing_and_junior
                ),
                "cet6Entries": len(self.scope.cet6_rows),
                "cet6Unique": len(self.scope.cet6_groups),
                "cet6Cet4Overlap": len(self.scope.cet6_cet4_overlap),
                "cet6HighOverlap": len(self.scope.cet6_high_overlap),
                "cet6JuniorOverlap": len(self.scope.cet6_junior_overlap),
                "cet6UnionOverlap": len(self.scope.cet6_union_overlap),
                "cet6Incremental": len(self.scope.cet6_incremental),
                "highStageCumulative": (
                    len(self.scope.junior_groups)
                    + len(self.scope.high_incremental)
                ),
                "cet4StageCumulative": (
                    len(self.scope.junior_groups)
                    + len(self.scope.high_incremental)
                    + len(self.scope.cet4_only)
                ),
                "cet6StageCumulative": (
                    len(self.scope.junior_groups)
                    + len(self.scope.high_incremental)
                    + len(self.scope.cet4_only)
                    + len(self.scope.cet6_incremental)
                ),
                "fourLayerTotal": (
                    len(self.scope.junior_groups)
                    + len(self.scope.high_incremental)
                    + len(self.scope.cet4_only)
                    + len(self.scope.cet6_incremental)
                ),
            },
            EXPECTED_COUNTS,
        )

    def test_high_missing_keeps_all_sixty_six_junior_overlaps(self) -> None:
        self.assertEqual(len(self.scope.high_missing_and_junior), 66)
        self.assertTrue(
            self.scope.high_missing_and_junior.issubset(
                set(self.scope.high_missing_cet4)
            )
        )
        self.assertEqual(
            len(set(self.scope.high_missing_cet4) - self.scope.high_missing_and_junior),
            580,
        )

    def test_cet4_only_is_disjoint_from_junior_and_high_school(self) -> None:
        self.assertFalse(set(self.scope.cet4_only) & self.scope.junior_set)
        self.assertFalse(set(self.scope.cet4_only) & self.scope.high_set)

    def test_cet6_incremental_is_disjoint_from_all_three_scopes(self) -> None:
        incremental = set(self.scope.cet6_incremental)
        self.assertEqual(len(self.scope.cet6_rows), 5301)
        self.assertEqual(len(self.scope.cet6_groups), 5296)
        self.assertEqual(len(incremental), 1092)
        self.assertFalse(incremental & set(self.scope.cet4_groups))
        self.assertFalse(incremental & self.scope.high_set)
        self.assertFalse(incremental & self.scope.junior_set)
        self.assertEqual(
            len(self.scope.cet6_union_overlap),
            len(self.scope.cet6_groups) - len(incremental),
        )

    def test_four_layer_buckets_are_mutually_exclusive(self) -> None:
        junior = set(self.scope.junior_groups)
        high = set(self.scope.high_incremental)
        cet4 = set(self.scope.cet4_only)
        cet6 = set(self.scope.cet6_incremental)
        self.assertEqual(len(junior), 1541)
        self.assertFalse(junior & high)
        self.assertFalse(junior & cet4)
        self.assertFalse(junior & cet6)
        self.assertFalse(high & cet4)
        self.assertFalse(high & cet6)
        self.assertFalse(cet4 & cet6)
        self.assertEqual(len(junior | high | cet4 | cet6), 6830)

    def test_source_hashes_are_fixed(self) -> None:
        self.assertEqual(
            self.scope.source_sha256,
            {
                "cet4Pdf": "122441523ecfd05868eeff62f299c91d44c19784451f148de2168d6c82c8531b",
                "juniorVocabulary": "51fa28d22d890429b91fd708bf74bb333301ca0dd88a7523447476f9a9a8988c",
                "juniorVocabularyWorkbook": "51fa28d22d890429b91fd708bf74bb333301ca0dd88a7523447476f9a9a8988c",
                "highSchoolVocabulary": "5c29c4b367ceadd65a9aaf78e83f372c30609a6267d9b3009f1cdfff281ed942",
                "cet6Pdf": "6e1aaceccd394dba98d8406fac131bb0f8dddc541b381d0830f5c2b3514b0ecd",
            },
        )


if __name__ == "__main__":
    unittest.main()
