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
                "cet4Unique": len(self.scope.cet4_groups),
                "juniorMatched": len(self.scope.junior_matched),
                "highIncremental": len(self.scope.high_incremental),
                "cet4Only": len(self.scope.cet4_only),
                "highMissingCet4": len(self.scope.high_missing_cet4),
                "juniorMissingCet4": len(self.scope.junior_missing_cet4),
                "highMissingAndJunior": len(
                    self.scope.high_missing_and_junior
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

    def test_source_hashes_are_fixed(self) -> None:
        self.assertEqual(
            self.scope.source_sha256,
            {
                "cet4Pdf": "122441523ecfd05868eeff62f299c91d44c19784451f148de2168d6c82c8531b",
                "juniorVocabulary": "51fa28d22d890429b91fd708bf74bb333301ca0dd88a7523447476f9a9a8988c",
                "juniorVocabularyWorkbook": "51fa28d22d890429b91fd708bf74bb333301ca0dd88a7523447476f9a9a8988c",
                "highSchoolVocabulary": "5c29c4b367ceadd65a9aaf78e83f372c30609a6267d9b3009f1cdfff281ed942",
            },
        )


if __name__ == "__main__":
    unittest.main()
