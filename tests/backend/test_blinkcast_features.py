"""Unit tests for Phase 1-3 BlinkCast x Readaria features."""

from datetime import datetime, timezone
import unittest

from backend.config.curated_topics import CURATED_TOPICS, list_curated_topics
from backend.services.curated_news_service import score_curated_article, select_top_articles
from backend.services.learning_engine import (
    compute_sm2_review,
    evaluate_level_test,
    extract_level_highlights,
)
from backend.services.sentence_tts_service import (
    estimate_sentence_timings,
    resolve_voice_persona,
    split_article_sentences,
)


class TestCuratedTopics(unittest.TestCase):
    def test_five_topics_configured_with_limit_ten(self):
        topics = list_curated_topics()
        self.assertEqual({t["id"] for t in topics}, {"tech", "finance", "sports", "lifestyle", "travel"})
        for t in topics:
            self.assertEqual(t["daily_limit"], 10)
            self.assertGreaterEqual(len(CURATED_TOPICS[t["id"]]["sources"]), 2)

    def test_select_top_articles_deduplicates_and_limits(self):
        now = datetime.now(timezone.utc)
        body = " ".join(["english"] * 350)
        articles = [
            {
                "title": f"Tech Story {i}",
                "link": f"https://example.com/story-{i}",
                "content": body,
                "summary": "Summary",
                "published": now,
            }
            for i in range(15)
        ]
        # Add duplicate title and short stub
        articles.append(
            {
                "title": "Tech Story 1",
                "link": "https://example.com/story-1-dup",
                "content": body,
                "published": now,
            }
        )
        articles.append(
            {
                "title": "Too short",
                "link": "https://example.com/short",
                "content": "Only five words here.",
                "published": now,
            }
        )
        selected = select_top_articles(articles, limit=10)
        self.assertEqual(len(selected), 10)
        self.assertGreater(score_curated_article(articles[0], now=now), 70.0)


class TestSentenceTTS(unittest.TestCase):
    def test_voice_persona_resolution(self):
        jack = resolve_voice_persona("jack")
        rose = resolve_voice_persona("rose")
        self.assertEqual(jack["gender"], "male")
        self.assertEqual(rose["gender"], "female")
        self.assertNotEqual(jack["edge_voice"], rose["edge_voice"])

    def test_sentence_split_preserves_decimals_and_abbreviations(self):
        text = "Dr. Smith said growth hit 3.5% in the U.S. today. Markets rallied! What happens next?"
        sentences = split_article_sentences(text)
        self.assertEqual(len(sentences), 3)
        self.assertIn("3.5%", sentences[0])
        self.assertIn("Dr. Smith", sentences[0])

    def test_timings_are_monotonic(self):
        timings = estimate_sentence_timings(["First sentence.", "Second longer sentence here."])
        self.assertEqual(len(timings), 2)
        self.assertEqual(timings[0]["start_ms"], 0)
        self.assertEqual(timings[1]["start_ms"], timings[0]["end_ms"])
        self.assertGreater(timings[1]["end_ms"], timings[1]["start_ms"])


class TestLearningEngine(unittest.TestCase):
    def test_level_test_scoring(self):
        all_right = {"q1": 0, "q2": 0, "q3": 0, "q4": 0, "q5": 0, "q6": 0}
        res_high = evaluate_level_test(all_right)
        self.assertEqual(res_high["reading_level"], "C2")
        self.assertEqual(res_high["score"], 100)

        all_wrong = {"q1": 3, "q2": 3, "q3": 3, "q4": 3, "q5": 3, "q6": 3}
        res_low = evaluate_level_test(all_wrong)
        self.assertEqual(res_low["reading_level"], "A2")

    def test_extract_level_highlights_filters_by_level(self):
        sentences = [
            "Although the policy was controversial, it mitigated unprecedented supply chain risks."
        ]
        b1_res = extract_level_highlights(sentences, reading_level="B1", known_words=set())
        c2_res = extract_level_highlights(sentences, reading_level="C2", known_words=set())
        b1_words = {w["word"] for w in b1_res["highlighted_words"]}
        self.assertIn("unprecedented", b1_words)
        self.assertEqual(len(c2_res["highlighted_words"]), 0)
        self.assertEqual(b1_res["hard_sentence_indices"], [0])

    def test_sm2_review_progression(self):
        r1 = compute_sm2_review(quality=5, ease_factor=2.5, interval_days=0, review_count=0)
        self.assertEqual(r1["interval_days"], 1)
        self.assertEqual(r1["review_count"], 1)
        r2 = compute_sm2_review(
            quality=5,
            ease_factor=r1["ease_factor"],
            interval_days=r1["interval_days"],
            review_count=r1["review_count"],
        )
        self.assertEqual(r2["interval_days"], 6)
        r_fail = compute_sm2_review(
            quality=1,
            ease_factor=r2["ease_factor"],
            interval_days=r2["interval_days"],
            review_count=r2["review_count"],
        )
        self.assertEqual(r_fail["interval_days"], 1)
        self.assertEqual(r_fail["review_count"], 0)


if __name__ == "__main__":
    unittest.main()
