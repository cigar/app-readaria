"""Unit tests for oMLX Studio service helpers (shadowing diff & cosine similarity)."""

import unittest

from backend.services.omlx_studio_service import _cosine_sim, compute_shadowing_diff


class TestOMLXStudioService(unittest.TestCase):
    def test_shadowing_diff_exact_match(self):
        res = compute_shadowing_diff(
            "The Federal Reserve kept interest rates steady.",
            "the federal reserve kept interest rates steady",
        )
        self.assertEqual(res["accuracy_score"], 100)
        self.assertEqual(res["correct_words"], 7)
        self.assertEqual(res["total_words"], 7)
        self.assertTrue(all(w["status"] == "correct" for w in res["word_results"]))

    def test_shadowing_diff_partial_match_marks_missed_and_substituted(self):
        res = compute_shadowing_diff(
            "The export controls could limit robotics supply.",
            "The export control could supply",
        )
        self.assertLess(res["accuracy_score"], 100)
        statuses = {w["word"].lower().strip("."): w["status"] for w in res["word_results"]}
        self.assertEqual(statuses["export"], "correct")
        self.assertIn(statuses["controls"], ("substituted", "missed"))
        self.assertIn(statuses["limit"], ("substituted", "missed"))

    def test_cosine_similarity_bounds(self):
        self.assertAlmostEqual(_cosine_sim([1.0, 0.0], [1.0, 0.0]), 1.0, places=5)
        self.assertAlmostEqual(_cosine_sim([1.0, 0.0], [0.0, 1.0]), 0.0, places=5)
        self.assertEqual(_cosine_sim([], []), 0.0)


if __name__ == "__main__":
    unittest.main()
