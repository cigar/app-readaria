"""English reading level assessment, CEFR vocabulary filtering, SRS notebook, and grammar analysis."""

from datetime import datetime, timedelta, timezone
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

CEFR_LEVELS = ("A2", "B1", "B2", "C1", "C2")
CEFR_RANK = {lvl: idx for idx, lvl in enumerate(CEFR_LEVELS)}

# Compact core A1/A2 high-frequency words excluded from "hard word" highlighting
_CORE_EASY_WORDS: Set[str] = {
    "the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not", "on", "with",
    "he", "as", "you", "do", "at", "this", "but", "his", "by", "from", "they", "we", "say", "her",
    "she", "or", "an", "will", "my", "one", "all", "would", "there", "their", "what", "so", "up",
    "out", "if", "about", "who", "get", "which", "go", "me", "when", "make", "can", "like", "time",
    "no", "just", "him", "know", "take", "people", "into", "year", "your", "good", "some", "could",
    "them", "see", "other", "than", "then", "now", "look", "only", "come", "its", "over", "think",
    "also", "back", "after", "use", "two", "how", "our", "work", "first", "well", "way", "even",
    "new", "want", "because", "any", "these", "give", "day", "most", "us", "is", "are", "was", "were",
    "been", "has", "had", "did", "does", "more", "very", "much", "many", "such", "may", "should",
    "must", "need", "world", "news", "today", "report", "said", "says", "company", "market", "game",
    "team", "city", "home", "life", "travel", "food", "story", "read", "study", "help", "find",
}

# Sample tiered words for CEFR tagging & quick filtering
_TIERED_WORDS: Dict[str, Set[str]] = {
    "B1": {
        "economy", "strategy", "consumer", "impact", "feature", "trend", "challenge", "evidence",
        "policy", "benefit", "schedule", "journey", "culture", "device", "platform", "investor",
    },
    "B2": {
        "sustainable", "innovation", "fluctuate", "infrastructure", "consensus", "momentum",
        "perspective", "resilient", "significant", "allocate", "phenomenon", "regulation",
        "substantial", "implement", "benchmark", "volatile",
    },
    "C1": {
        "unprecedented", "ubiquitous", "mitigate", "proliferate", "paradigm", "exacerbate",
        "ambiguous", "scrutiny", "disparity", "pragmatic", "ramification", "consolidate",
        "repercussion", "lucrative", "empirical", "stringent",
    },
    "C2": {
        "obfuscate", "ephemeral", "recalcitrant", "quintessential", "disenfranchise", "surreptitious",
        "magnanimous", "perspicacious", "anachronistic", "insidious", "esoteric", "ostensible",
    },
}

_COMPLEX_CLAUSE_MARKERS = (
    "although", "though", "whereas", "nevertheless", "notwithstanding", "provided that",
    "inasmuch as", "which", "whose", "whom", "whereby", "despite", "moreover", "consequently",
)

LEVEL_TEST_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "q1",
        "level": "A2",
        "prompt": "Choose the best word: She ____ to the airport early to catch her flight.",
        "options": ["went", "go", "going", "gone"],
        "answer_index": 0,
    },
    {
        "id": "q2",
        "level": "B1",
        "prompt": "What does 'sustainable' most closely mean in 'sustainable energy'?",
        "options": [
            "Able to continue over a long time without harming resources",
            "Extremely expensive to produce",
            "Only available during winter",
            "Impossible to measure",
        ],
        "answer_index": 0,
    },
    {
        "id": "q3",
        "level": "B2",
        "prompt": "Reading: 'Despite initial skepticism, the policy yielded substantial gains in productivity.' What happened?",
        "options": [
            "People doubted it at first, but it worked very well",
            "The policy was canceled due to protests",
            "Productivity dropped after the policy started",
            "Everyone agreed on the policy immediately",
        ],
        "answer_index": 0,
    },
    {
        "id": "q4",
        "level": "B2",
        "prompt": "Choose the best fit: Central banks raise interest rates to ____ inflation.",
        "options": ["curb", "inflate", "neglect", "imitate"],
        "answer_index": 0,
    },
    {
        "id": "q5",
        "level": "C1",
        "prompt": "What does 'exacerbate' mean in 'Supply chain bottlenecks exacerbated rising costs'?",
        "options": [
            "Made a bad situation worse",
            "Completely solved a problem",
            "Delayed a decision politely",
            "Replaced an older system",
        ],
        "answer_index": 0,
    },
    {
        "id": "q6",
        "level": "C2",
        "prompt": "Reading: 'The report's ostensible neutrality barely veiled its partisan slant.' The report is:",
        "options": [
            "Appearing neutral on the surface, but actually biased",
            "Universally praised for its objectivity",
            "Written in an overly technical style",
            "Completely unrelated to politics",
        ],
        "answer_index": 0,
    },
]


def evaluate_level_test(answers: Dict[str, int]) -> Dict[str, Any]:
    """Score the 6-question placement test and return CEFR reading level."""
    weights = {"A2": 10, "B1": 15, "B2": 20, "C1": 25, "C2": 30}
    max_score = sum(weights[q["level"]] for q in LEVEL_TEST_QUESTIONS)
    earned = 0
    correct_count = 0

    for q in LEVEL_TEST_QUESTIONS:
        if answers.get(q["id"]) == q["answer_index"]:
            earned += weights[q["level"]]
            correct_count += 1

    pct = round((earned / max_score) * 100) if max_score else 0
    if pct >= 85:
        level = "C2"
    elif pct >= 70:
        level = "C1"
    elif pct >= 50:
        level = "B2"
    elif pct >= 30:
        level = "B1"
    else:
        level = "A2"

    return {
        "reading_level": level,
        "score": pct,
        "correct_count": correct_count,
        "total_questions": len(LEVEL_TEST_QUESTIONS),
    }


def estimate_word_cefr(word: str) -> str:
    """Estimate CEFR tier of an English word."""
    w = word.lower().strip()
    if w in _CORE_EASY_WORDS or len(w) <= 3:
        return "A2"
    for lvl in ("C2", "C1", "B2", "B1"):
        if w in _TIERED_WORDS[lvl]:
            return lvl
    if len(w) >= 12:
        return "C1"
    if len(w) >= 9:
        return "B2"
    if len(w) >= 6:
        return "B1"
    return "A2"


def extract_level_highlights(
    sentences: List[str],
    reading_level: str = "B1",
    known_words: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Identify above-level vocabulary and complex sentences for a given CEFR level."""
    user_rank = CEFR_RANK.get(reading_level.upper(), 1)
    known = {w.lower() for w in (known_words or set())}
    hard_words: Dict[str, str] = {}
    hard_sentence_indices: List[int] = []

    for idx, sent in enumerate(sentences):
        tokens = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", sent)
        above_level_in_sent = 0
        for tok in tokens:
            low = tok.lower()
            if low in known or low in _CORE_EASY_WORDS or len(low) <= 3:
                continue
            tier = estimate_word_cefr(low)
            if CEFR_RANK.get(tier, 0) > user_rank:
                hard_words[low] = tier
                above_level_in_sent += 1

        lowered_sent = sent.lower()
        has_marker = any(re.search(rf"\b{re.escape(m)}\b", lowered_sent) for m in _COMPLEX_CLAUSE_MARKERS)
        if len(tokens) >= 18 or (has_marker and len(tokens) >= 12) or above_level_in_sent >= 2:
            hard_sentence_indices.append(idx)

    return {
        "reading_level": reading_level.upper(),
        "highlighted_words": [
            {"word": word, "cefr_level": tier}
            for word, tier in sorted(hard_words.items())
        ],
        "hard_sentence_indices": hard_sentence_indices,
    }


def compute_sm2_review(
    quality: int,
    ease_factor: float,
    interval_days: int,
    review_count: int,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """SM-2 spaced repetition schedule update (`quality` in 0..5)."""
    now = now or datetime.now(timezone.utc)
    q = max(0, min(5, int(quality)))
    ef = float(ease_factor or 2.5)

    if q < 3:
        new_interval = 1
        new_reps = 0
        mastery = 0
    else:
        if review_count == 0:
            new_interval = 1
        elif review_count == 1:
            new_interval = 6
        else:
            new_interval = max(1, round(interval_days * ef))
        new_reps = review_count + 1
        mastery = min(5, new_reps)

    ef = ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    ef = max(1.3, round(ef, 2))
    next_review = now + timedelta(days=new_interval)

    return {
        "ease_factor": ef,
        "interval_days": new_interval,
        "review_count": new_reps,
        "mastery_level": mastery,
        "next_review_at": next_review,
    }


class LearningEngine:
    """Manages user reading level, vocabulary notebook, and cached sentence grammar analysis."""

    def __init__(self, db_manager: Any, openai_client: Any = None):
        self.db_manager = db_manager
        self.openai_client = openai_client

    def save_user_level(self, user_id: str, reading_level: str, score: int) -> None:
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE users
                    SET english_level = %s,
                        english_level_score = %s,
                        english_level_tested_at = CURRENT_TIMESTAMP
                    WHERE id = %s
                    """,
                    (reading_level, score, user_id),
                )
                self.db_manager.pg_conn.commit()

    def get_user_level(self, user_id: str) -> Dict[str, Any]:
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT english_level, english_level_score, english_level_tested_at
                    FROM users WHERE id = %s
                    """,
                    (user_id,),
                )
                row = cur.fetchone()
        if not row:
            return {"reading_level": "B1", "score": None, "tested_at": None}
        return {
            "reading_level": row[0] or "B1",
            "score": row[1],
            "tested_at": row[2].isoformat() if row[2] else None,
        }

    def add_vocab_item(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        word = payload["word"].strip().lower()
        cefr = payload.get("cefr_level") or estimate_word_cefr(word)
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO user_vocab_items (
                        user_id, word, lemma, phonetic, definition_zh, definition_en,
                        part_of_speech, cefr_level, article_id, sentence_index, context_sentence
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (user_id, word) DO UPDATE SET
                        phonetic = COALESCE(EXCLUDED.phonetic, user_vocab_items.phonetic),
                        definition_zh = COALESCE(EXCLUDED.definition_zh, user_vocab_items.definition_zh),
                        definition_en = COALESCE(EXCLUDED.definition_en, user_vocab_items.definition_en),
                        article_id = COALESCE(EXCLUDED.article_id, user_vocab_items.article_id),
                        sentence_index = COALESCE(EXCLUDED.sentence_index, user_vocab_items.sentence_index),
                        context_sentence = COALESCE(EXCLUDED.context_sentence, user_vocab_items.context_sentence),
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING id, word, cefr_level, mastery_level, next_review_at
                    """,
                    (
                        user_id,
                        word,
                        payload.get("lemma") or word,
                        payload.get("phonetic"),
                        payload.get("definition_zh"),
                        payload.get("definition_en"),
                        payload.get("part_of_speech"),
                        cefr,
                        payload.get("article_id"),
                        payload.get("sentence_index"),
                        payload.get("context_sentence"),
                    ),
                )
                row = cur.fetchone()
                self.db_manager.pg_conn.commit()
        return {
            "id": row[0],
            "word": row[1],
            "cefr_level": row[2],
            "mastery_level": row[3],
            "next_review_at": row[4].isoformat() if row[4] else None,
        }

    def list_vocab_items(self, user_id: str, due_only: bool = False) -> List[Dict[str, Any]]:
        due_clause = "AND next_review_at <= CURRENT_TIMESTAMP" if due_only else ""
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT id, word, lemma, phonetic, definition_zh, definition_en,
                           part_of_speech, cefr_level, article_id, sentence_index,
                           context_sentence, mastery_level, next_review_at, review_count
                    FROM user_vocab_items
                    WHERE user_id = %s {due_clause}
                    ORDER BY next_review_at ASC, id DESC
                    """,
                    (user_id,),
                )
                rows = cur.fetchall()
        return [
            {
                "id": r[0],
                "word": r[1],
                "lemma": r[2],
                "phonetic": r[3],
                "definition_zh": r[4],
                "definition_en": r[5],
                "part_of_speech": r[6],
                "cefr_level": r[7],
                "article_id": r[8],
                "sentence_index": r[9],
                "context_sentence": r[10],
                "mastery_level": r[11],
                "next_review_at": r[12].isoformat() if r[12] else None,
                "review_count": r[13],
            }
            for r in rows
        ]

    def review_vocab_item(self, user_id: str, vocab_id: int, quality: int) -> Optional[Dict[str, Any]]:
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ease_factor, interval_days, review_count
                    FROM user_vocab_items
                    WHERE id = %s AND user_id = %s
                    """,
                    (vocab_id, user_id),
                )
                row = cur.fetchone()
                if not row:
                    return None
                updated = compute_sm2_review(
                    quality=quality,
                    ease_factor=row[0],
                    interval_days=row[1],
                    review_count=row[2],
                )
                cur.execute(
                    """
                    UPDATE user_vocab_items
                    SET ease_factor = %s,
                        interval_days = %s,
                        review_count = %s,
                        mastery_level = %s,
                        next_review_at = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = %s AND user_id = %s
                    """,
                    (
                        updated["ease_factor"],
                        updated["interval_days"],
                        updated["review_count"],
                        updated["mastery_level"],
                        updated["next_review_at"],
                        vocab_id,
                        user_id,
                    ),
                )
                self.db_manager.pg_conn.commit()
        return {
            "id": vocab_id,
            "mastery_level": updated["mastery_level"],
            "interval_days": updated["interval_days"],
            "next_review_at": updated["next_review_at"].isoformat(),
        }

    def analyze_sentence_with_cache(
        self,
        article_id: int,
        sentence_index: int,
        target_sentence: str,
        reading_level: str = "B1",
    ) -> Dict[str, Any]:
        level = reading_level.upper()
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT analysis_json
                    FROM sentence_grammar_analyses
                    WHERE article_id = %s AND sentence_index = %s AND reading_level = %s
                    """,
                    (article_id, sentence_index, level),
                )
                row = cur.fetchone()
        if row:
            data = row[0] if isinstance(row[0], dict) else json.loads(row[0])
            zh = str(data.get("translation_zh") or "")
            if zh and not zh.startswith("（当前未配置") and not zh.startswith("(当前未配置"):
                return {"cached": True, "reading_level": level, "analysis": data}

        analysis, from_llm = self._generate_sentence_analysis(target_sentence, level)
        if from_llm:
            with self.db_manager.connection_scope():
                with self.db_manager.pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO sentence_grammar_analyses
                            (article_id, sentence_index, target_sentence, reading_level, analysis_json)
                        VALUES (%s, %s, %s, %s, %s::jsonb)
                        ON CONFLICT (article_id, sentence_index, reading_level) DO UPDATE SET
                            analysis_json = EXCLUDED.analysis_json
                        """,
                        (article_id, sentence_index, target_sentence, level, json.dumps(analysis, ensure_ascii=False)),
                    )
                    self.db_manager.pg_conn.commit()

        return {"cached": False, "reading_level": level, "analysis": analysis}

    def _generate_sentence_analysis(self, sentence: str, level: str) -> tuple[Dict[str, Any], bool]:
        prompt = (
            f"You are an English reading tutor for a {level} CEFR Chinese learner.\n"
            f"Analyze this English sentence: \"{sentence}\"\n"
            "Return ONLY valid JSON (no markdown, no explanation outside JSON) with keys:\n"
            "- translation_zh (string: natural Simplified Chinese translation)\n"
            "- grammar_structure (string: clear Chinese explanation of main clause, tense, and syntax)\n"
            "- clause_breakdown (array of strings: break the sentence into logical clauses with brief Chinese labels)\n"
            "- key_vocabulary (array of 2-5 objects with keys word, cefr_level, meaning_zh)\n"
            "- level_tip (string: 1 concise Chinese study tip tailored for this CEFR level)"
        )

        # 1. Try injected openai_client if available
        if self.openai_client is not None:
            try:
                from core.config.settings import settings as _app_settings
                model_name = getattr(_app_settings, "openai_model", None) or "gpt-4o-mini"
                resp = self.openai_client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.2,
                )
                content = (resp.choices[0].message.content or "").strip()
                parsed = self._parse_llm_json(content)
                if parsed:
                    return parsed, True
            except Exception as exc:
                logger.warning("Injected openai_client analysis failed: %s", exc)

        # 2. Directly call configured OpenAI-compatible free LLM (e.g. Cloudflare Workers AI Llama 3.3 / Ollama)
        try:
            import httpx
            from core.config.settings import settings as _app_settings

            base_url = (getattr(_app_settings, "openai_base_url", "") or "").strip().rstrip("/")
            api_key = (getattr(_app_settings, "openai_api_key", "") or "").strip()
            model_name = (getattr(_app_settings, "openai_model", "") or "@cf/meta/llama-3.3-70b-instruct-fp8-fast").strip()
            if base_url and api_key:
                endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
                with httpx.Client(timeout=25.0) as client:
                    resp = client.post(
                        endpoint,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                            "User-Agent": "Mozilla/5.0 Readaria/1.0",
                        },
                        json={
                            "model": model_name,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.2,
                            "max_tokens": 900,
                        },
                    )
                if resp.status_code == 200:
                    body = resp.json()
                    content = (
                        ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                    ).strip()
                    parsed = self._parse_llm_json(content)
                    if parsed:
                        return parsed, True
                else:
                    logger.warning("Direct LLM HTTP %s: %s", resp.status_code, resp.text[:200])
        except Exception as exc:
            logger.warning("Direct LLM sentence analysis failed, using rule-based fallback: %s", exc)

        # Deterministic rule-based fallback when LLM is temporarily unavailable
        tokens = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", sentence)
        user_rank = CEFR_RANK.get(level, 1)
        key_vocab = []
        seen: set[str] = set()
        for tok in tokens:
            low = tok.lower()
            if low in seen or low in _CORE_EASY_WORDS or len(low) <= 3:
                continue
            tier = estimate_word_cefr(low)
            if CEFR_RANK.get(tier, 0) > user_rank:
                seen.add(low)
                key_vocab.append({"word": low, "cefr_level": tier, "meaning_zh": "超纲词（可点击查词收藏）"})

        clauses = [c.strip() for c in re.split(r"[,;—–]+", sentence) if c.strip()]
        return (
            {
                "translation_zh": "（在线 AI 精讲暂时繁忙，当前展示本地分句拆解，请稍后重试）",
                "grammar_structure": f"共 {len(tokens)} 词，包含 {len(clauses)} 个语义分句",
                "clause_breakdown": clauses,
                "key_vocabulary": key_vocab[:8],
                "level_tip": f"已按你当前的 {level} 阅读等级自动标出超纲词汇。",
            },
            False,
        )

    @staticmethod
    def _parse_llm_json(content: str) -> Optional[Dict[str, Any]]:
        if not content:
            return None
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned).strip()
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                    return parsed if isinstance(parsed, dict) else None
                except Exception:
                    return None
            return None
