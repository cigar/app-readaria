"""Unified oMLX Studio Service:
1. NotebookLM-style Two-Host Dialogue Podcast (ciga-chat + Kokoro/ciga-tts + ffmpeg)
2. Shadowing / Read-Aloud Pronunciation Scoring (ciga-asr + word diff)
3. Bilingual Eyes-Closed Audio Lesson (ciga-tts Qwen3-TTS)
4. Cross-Lingual Semantic Search & Curated Deduplication (ciga-embedding + ciga-rerank)
5. Photo / Screenshot OCR to Study Article (ciga-vision VLM)
"""

import base64
import difflib
import hashlib
import logging
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _omlx_base_and_key() -> Tuple[str, str]:
    from core.config.settings import settings

    base = (getattr(settings, "openai_base_url", "") or "").strip().rstrip("/")
    key = (getattr(settings, "openai_api_key", "") or "").strip()
    return base, key


def _normalize_word(w: str) -> str:
    return re.sub(r"[^a-z0-9']", "", (w or "").lower())


def compute_shadowing_diff(reference_text: str, spoken_text: str) -> Dict[str, Any]:
    """Compute word-level alignment and accuracy score (0-100) between reference and ASR transcript."""
    ref_raw = [t for t in re.split(r"\s+", (reference_text or "").strip()) if t]
    hyp_raw = [t for t in re.split(r"\s+", (spoken_text or "").strip()) if t]

    ref_norm = [_normalize_word(w) for w in ref_raw]
    hyp_norm = [_normalize_word(w) for w in hyp_raw]

    matcher = difflib.SequenceMatcher(None, ref_norm, hyp_norm)
    word_results: List[Dict[str, Any]] = []
    correct_count = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i1, i2):
                correct_count += 1
                word_results.append({"word": ref_raw[k], "status": "correct", "spoken": hyp_raw[j1 + (k - i1)]})
        elif tag == "replace":
            span = max(i2 - i1, j2 - j1)
            for offset in range(i2 - i1):
                spoken_tok = hyp_raw[j1 + offset] if (j1 + offset) < j2 else ""
                word_results.append({"word": ref_raw[i1 + offset], "status": "substituted", "spoken": spoken_tok})
        elif tag == "delete":
            for k in range(i1, i2):
                word_results.append({"word": ref_raw[k], "status": "missed", "spoken": ""})

    total = max(len(ref_raw), 1)
    accuracy = round((correct_count / total) * 100)
    missed = [r["word"] for r in word_results if r["status"] in ("missed", "substituted")]

    if accuracy >= 92:
        feedback = "发音非常清晰准确！可以尝试提高一点语速，模仿母语者的连读与重音节奏。"
    elif accuracy >= 75:
        sample = "、".join(missed[:4])
        feedback = f"整体不错（{accuracy}%），建议重点重读以下词：{sample}。"
    else:
        sample = "、".join(missed[:5])
        feedback = f"识别匹配度 {accuracy}%，建议先听原声慢速跟读，重点留意：{sample}。"

    return {
        "transcript": spoken_text.strip(),
        "accuracy_score": accuracy,
        "correct_words": correct_count,
        "total_words": len(ref_raw),
        "word_results": word_results,
        "feedback_zh": feedback,
    }


def _cosine_sim(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class OMLXStudioService:
    """Orchestrates oMLX multi-model capabilities with safe fallbacks and disk caching."""

    def __init__(self, speech_service: Any = None):
        self.speech_service = speech_service
        self.dialogue_dir = Path("audio_cache/dialogue")
        self.bilingual_dir = Path("audio_cache/bilingual")
        self.dialogue_dir.mkdir(parents=True, exist_ok=True)
        self.bilingual_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _resolve_dialogue_lang(title: str, text: str, explicit_lang: Optional[str] = None) -> str:
        if explicit_lang and str(explicit_lang).strip().lower() in ("zh", "en"):
            return str(explicit_lang).strip().lower()
        sample = f"{title or ''} {(text or '')[:300]}"
        return "zh" if len(re.findall(r"[\u4e00-\u9fff]", sample)) >= 6 else "en"

    @staticmethod
    def _build_dialogue_prompt(title: str, cleaned_text: str, reading_level: str, lang: str) -> str:
        if lang == "zh":
            return (
                "你正在制作一档像 Google NotebookLM 一样自然、有深度、轻松好听的中文双人播客节目。\n"
                f'文章标题："{title}"\n'
                f'文章内容："{cleaned_text}"\n'
                "请编写一段 8 轮对话，由男主播 Jack（好奇、善于提问拆解）与女主播 Rose（观点犀利、表达温暖自然）交替主持。\n"
                "要求：\n"
                "- 全程使用自然口语化的简体中文（遇到专有英文术语可自然保留），每轮 1~2 句（30~65 字），节奏像真实对谈而不是念稿。\n"
                "- 提炼文章最核心的 2~3 个洞察或实用结论，让听众闭着眼也能听懂。\n"
                '只返回合法 JSON，字段为：podcast_title (字符串), turns (数组，每项包含 speaker ("jack" 或 "rose"), text (中文口播台词), translation_zh (留空字符串 ""))。'
            )
        return (
            f"You are creating a lively NotebookLM-style English learning podcast for a {reading_level} CEFR Chinese learner.\n"
            f'Article title: "{title}"\n'
            f'Article content: "{cleaned_text}"\n'
            "Write a natural, engaging 8-turn conversation between two hosts: Jack (curious American male host) and Rose (insightful American female co-host).\n"
            "Rules:\n"
            "- Alternate speakers naturally (jack / rose), keep each turn 1-2 crisp spoken sentences (18-35 words).\n"
            "- Explain key ideas clearly and naturally spotlight 2-3 useful words/phrases.\n"
            'Return ONLY valid JSON with keys: podcast_title (string), turns (array of objects with keys: speaker ("jack" or "rose"), text (English spoken line), translation_zh (Simplified Chinese translation)).'
        )

    # 1. NotebookLM-style Two-Host Dialogue Podcast
    async def generate_dialogue_podcast(
        self,
        *,
        title: str,
        text: str,
        reading_level: str = "B2",
        lang: Optional[str] = None,
    ) -> Dict[str, Any]:
        cleaned_text = re.sub(r"\s+", " ", (text or "")).strip()[:4500]
        if not cleaned_text:
            raise ValueError("Article text is empty")

        effective_lang = self._resolve_dialogue_lang(title, cleaned_text, lang)
        cache_key = hashlib.sha256(
            f"dlg_v2:{effective_lang}:{reading_level}:{title}:{cleaned_text[:1000]}".encode("utf-8")
        ).hexdigest()[:24]
        audio_file = self.dialogue_dir / f"{cache_key}.mp3"
        meta_file = self.dialogue_dir / f"{cache_key}.json"

        if audio_file.exists() and meta_file.exists() and audio_file.stat().st_size > 1000:
            import json
            cached = json.loads(meta_file.read_text(encoding="utf-8"))
            cached["cached"] = True
            return cached

        prompt = self._build_dialogue_prompt(title, cleaned_text, reading_level, effective_lang)
        from backend.nlp.openai_client import call_llm_json

        parsed = call_llm_json(prompt, max_tokens=1800, temperature=0.45)
        if not parsed or not isinstance(parsed.get("turns"), list) or not parsed["turns"]:
            raise RuntimeError("Failed to generate dialogue script")

        turns = []
        for idx, t in enumerate(parsed["turns"][:12]):
            spk = str(t.get("speaker") or ("jack" if idx % 2 == 0 else "rose")).strip().lower()
            if spk not in ("jack", "rose"):
                spk = "jack" if idx % 2 == 0 else "rose"
            line = str(t.get("text") or "").strip()
            zh = str(t.get("translation_zh") or "").strip()
            if line:
                turns.append({"index": len(turns), "speaker": spk, "text": line, "translation_zh": zh})

        if not turns:
            raise RuntimeError("Dialogue script contained no valid turns")

        # Synthesize each turn with distinct Jack/Rose voices, measure real durations, and concatenate via ffmpeg
        turn_bytes: List[bytes] = []
        for turn in turns:
            audio_chunk = await self._synthesize_turn(turn["text"], turn["speaker"], lang=effective_lang)
            turn_bytes.append(audio_chunk)

        merged_mp3, durations_ms = self._concat_mp3_chunks_with_timings(turn_bytes, turns)
        audio_file.write_bytes(merged_mp3)

        cursor_ms = 0
        for turn, dur_ms in zip(turns, durations_ms):
            turn["start_ms"] = cursor_ms
            turn["end_ms"] = cursor_ms + dur_ms
            cursor_ms += dur_ms

        import json
        result = {
            "cache_key": cache_key,
            "podcast_title": parsed.get("podcast_title") or f"{title} · 双人播客",
            "reading_level": reading_level,
            "lang": effective_lang,
            "audio_url": f"/api/v1/omlx/dialogue-audio/{cache_key}",
            "duration_ms": cursor_ms,
            "turns": turns,
            "cached": False,
        }
        meta_file.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result

    async def generate_dialogue_script_only(
        self,
        *,
        title: str,
        text: str,
        reading_level: str = "B2",
        lang: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fast (~2s) script-only generation so frontend can start playing Turn 0 immediately."""
        import json

        cleaned_text = re.sub(r"\s+", " ", (text or "")).strip()[:4500]
        if not cleaned_text:
            raise ValueError("Article text is empty")

        effective_lang = self._resolve_dialogue_lang(title, cleaned_text, lang)
        cache_key = hashlib.sha256(
            f"dlg_v2:{effective_lang}:{reading_level}:{title}:{cleaned_text[:1000]}".encode("utf-8")
        ).hexdigest()[:24]
        meta_file = self.dialogue_dir / f"{cache_key}.json"
        script_file = self.dialogue_dir / f"{cache_key}_script.json"

        # If full pre-merged audio already exists, return it with audio_url for instant play
        if meta_file.exists() and (self.dialogue_dir / f"{cache_key}.mp3").exists():
            cached = json.loads(meta_file.read_text(encoding="utf-8"))
            cached["cached"] = True
            return cached

        if script_file.exists():
            cached = json.loads(script_file.read_text(encoding="utf-8"))
            cached["cached"] = True
            return cached

        prompt = self._build_dialogue_prompt(title, cleaned_text, reading_level, effective_lang)
        from backend.nlp.openai_client import call_llm_json

        parsed = call_llm_json(prompt, max_tokens=1800, temperature=0.45)
        if not parsed or not isinstance(parsed.get("turns"), list) or not parsed["turns"]:
            raise RuntimeError("Failed to generate dialogue script")

        turns = []
        for idx, t in enumerate(parsed["turns"][:12]):
            spk = str(t.get("speaker") or ("jack" if idx % 2 == 0 else "rose")).strip().lower()
            if spk not in ("jack", "rose"):
                spk = "jack" if idx % 2 == 0 else "rose"
            line = str(t.get("text") or "").strip()
            zh = str(t.get("translation_zh") or "").strip()
            if line:
                turns.append({"index": len(turns), "speaker": spk, "text": line, "translation_zh": zh})

        if not turns:
            raise RuntimeError("Dialogue script contained no valid turns")

        result = {
            "cache_key": cache_key,
            "podcast_title": parsed.get("podcast_title") or f"{title} · 双人播客",
            "reading_level": reading_level,
            "lang": effective_lang,
            "audio_url": None,
            "turns": turns,
            "cached": False,
        }
        script_file.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result

    @staticmethod
    def _morning_cache_key(day: str, lang: str, source: str = "curated", user_id: Optional[str] = None) -> str:
        eff_lang = "zh" if str(lang or "").strip().lower().startswith("zh") else "en"
        if source == "feeds" and user_id:
            uid_hash = hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()[:10]
            return f"morning_{day}_feeds_{uid_hash}_{eff_lang}"
        return f"morning_{day}_zh" if eff_lang == "zh" else f"morning_{day}"

    def get_cached_morning_briefing(
        self,
        issue_date: Optional[str] = None,
        lang: str = "en",
        source: str = "curated",
        user_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        import json
        from datetime import date

        day = issue_date or date.today().isoformat()
        eff_lang = "zh" if str(lang or "").strip().lower().startswith("zh") else "en"
        cache_key = self._morning_cache_key(day, eff_lang, source=source, user_id=user_id)
        meta_file = self.dialogue_dir / f"{cache_key}.json"
        audio_file = self.dialogue_dir / f"{cache_key}.mp3"
        if meta_file.exists() and audio_file.exists() and audio_file.stat().st_size > 1000:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            data["cached"] = True
            data.setdefault("lang", eff_lang)
            data.setdefault("source", source)
            return data
        return None

    async def generate_daily_morning_briefing(
        self,
        *,
        db_manager: Any,
        issue_date: Optional[str] = None,
        reading_level: str = "B2",
        lang: str = "en",
        source: str = "curated",
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Pick Top headlines from curated topics or user's own RSS feeds and synthesize a 5-min two-host Morning Briefing."""
        import json
        from datetime import date
        from backend.services.curated_news_service import CuratedNewsService

        day = issue_date or date.today().isoformat()
        eff_lang = "zh" if str(lang or "").strip().lower().startswith("zh") else "en"
        eff_source = "feeds" if str(source or "").strip().lower() == "feeds" else "curated"
        existing = self.get_cached_morning_briefing(day, lang=eff_lang, source=eff_source, user_id=user_id)
        if existing:
            return existing

        headlines = []
        if eff_source == "feeds" and user_id:
            try:
                user_articles = db_manager.get_user_articles(user_id, limit=6) if hasattr(db_manager, "get_user_articles") else []
                for art in (user_articles or [])[:6]:
                    title_str = str(art.get("title") or "").strip()
                    summary_str = str(art.get("ai_summary") or art.get("summary") or art.get("content") or "").strip()[:220]
                    src_name = str(art.get("feed_name") or art.get("source") or "RSS").strip()
                    if title_str:
                        headlines.append(f"[{src_name}] {title_str} — {summary_str}")
            except Exception as exc:
                logger.warning("Failed to fetch user RSS articles for feeds morning briefing: %s", exc)
            if not headlines:
                raise RuntimeError("你的个人订阅源暂无最新文章，请先添加订阅源或切换至精选早报")
        else:
            curated = CuratedNewsService(db_manager=db_manager, rss_fetcher=None).get_daily_curated(issue_date=day)
            articles_by_topic = curated.get("articles_by_topic") or {}
            for topic_id, arts in articles_by_topic.items():
                if arts:
                    top = arts[0]
                    headlines.append(
                        f"[{topic_id.upper()}] {top.get('title', '')} — {(top.get('summary') or '')[:220]}"
                    )
            if not headlines:
                raise RuntimeError("今日精选文章尚未就绪，请先刷新今日精选")

        joined = "\n".join(headlines)
        if eff_lang == "zh":
            source_desc = "你个人 RSS 订阅源的最新精选文章" if eff_source == "feeds" else "今日各领域头条（涵盖中文精选、科技、财经、体育、生活、旅行）"
            prompt = (
                f"你正在制作《BlinkCast 今日双人早报 ({day})》—— 一档像 Google NotebookLM 一样自然好听的 10 轮中文双人播客早报。\n"
                f"{source_desc}：\n{joined}\n\n"
                "请编写 Jack（男主播，提问犀利轻松）与 Rose（女主播，解读温暖有洞察）的 10 轮口语化对话：\n"
                "- 第 1 轮：温暖早安开场，预告今天最值得关注的 3~4 条热点。\n"
                "- 第 2~8 轮：自然串联各个头条，讲清背景与核心影响，专有名词可自然保留英文。\n"
                "- 第 9~10 轮：一句话总结今日关键趋势并道别。\n"
                "每轮 1~2 句（35~65 字），像真实电台对谈。\n"
                '只返回合法 JSON，字段为：podcast_title (字符串), key_vocab (空数组 []), turns (数组，每项 {speaker: "jack"|"rose", text: 中文口播, translation_zh: ""})。'
            )
        else:
            prompt = (
                f"You are producing 'BlinkCast Global Morning Briefing ({day})' — a brisk, friendly 10-turn NotebookLM-style two-host English podcast for a {reading_level} CEFR Chinese learner.\n"
                f"Today's Top headlines:\n{joined}\n\n"
                "Write a natural 10-turn conversation between Jack and Rose:\n"
                "- Turn 1: Warm morning intro previewing today's top stories.\n"
                "- Turns 2-8: Cover the top headlines with smooth transitions, crisp insights, and natural spoken phrasing.\n"
                "- Turns 9-10: Quick recap of 3 useful words/phrases from today's briefing + friendly sign-off.\n"
                "Keep each turn 1-2 sentences (20-38 words).\n"
                'Return ONLY valid JSON with keys: podcast_title (string), key_vocab (array of 3-5 objects {word, meaning_zh}), turns (array of {speaker: "jack"|"rose", text, translation_zh}).'
            )
        from backend.nlp.openai_client import call_llm_json

        parsed = call_llm_json(prompt, max_tokens=2200, temperature=0.45)
        if not parsed or not isinstance(parsed.get("turns"), list) or not parsed["turns"]:
            raise RuntimeError("早报脚本生成失败")

        turns = []
        for idx, t in enumerate(parsed["turns"][:12]):
            spk = str(t.get("speaker") or ("jack" if idx % 2 == 0 else "rose")).strip().lower()
            if spk not in ("jack", "rose"):
                spk = "jack" if idx % 2 == 0 else "rose"
            line = str(t.get("text") or "").strip()
            zh = str(t.get("translation_zh") or "").strip()
            if line:
                turns.append({"index": len(turns), "speaker": spk, "text": line, "translation_zh": zh})

        turn_bytes: List[bytes] = []
        for turn in turns:
            turn_bytes.append(await self._synthesize_turn(turn["text"], turn["speaker"], lang=eff_lang))

        merged_mp3, durations_ms = self._concat_mp3_chunks_with_timings(turn_bytes, turns)
        cache_key = self._morning_cache_key(day, eff_lang, source=eff_source, user_id=user_id)
        audio_file = self.dialogue_dir / f"{cache_key}.mp3"
        meta_file = self.dialogue_dir / f"{cache_key}.json"
        audio_file.write_bytes(merged_mp3)

        cursor_ms = 0
        for turn, dur_ms in zip(turns, durations_ms):
            turn["start_ms"] = cursor_ms
            turn["end_ms"] = cursor_ms + dur_ms
            cursor_ms += dur_ms

        if eff_source == "feeds":
            default_title = f"我的订阅双人早报 ({day})"
        else:
            default_title = f"今日中文双人早报 ({day})" if eff_lang == "zh" else f"今日全球外刊双人早报 ({day})"
        result = {
            "cache_key": cache_key,
            "issue_date": day,
            "lang": eff_lang,
            "source": eff_source,
            "podcast_title": parsed.get("podcast_title") or default_title,
            "reading_level": reading_level,
            "key_vocab": parsed.get("key_vocab") or [],
            "audio_url": f"/api/v1/omlx/dialogue-audio/{cache_key}",
            "duration_ms": cursor_ms,
            "turns": turns,
            "cached": False,
        }
        meta_file.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result

    async def answer_dialogue_question(
        self,
        *,
        question: str,
        podcast_title: str,
        turns: List[Dict[str, Any]],
        reading_level: str = "B2",
    ) -> Dict[str, Any]:
        from backend.nlp.openai_client import call_llm_json

        transcript = "\n".join(
            f"{str(t.get('speaker', 'host')).title()}: {t.get('text', '')}"
            for t in (turns or [])[:16]
        )
        prompt = (
            f"You are Rose, the friendly co-host of the English learning podcast '{podcast_title}' for a {reading_level} CEFR Chinese learner.\n"
            f"Podcast transcript:\n{transcript}\n\n"
            f"The listener paused and asked: \"{question}\"\n"
            "Answer concisely and clearly in Simplified Chinese (mixing key English terms where helpful), grounded in the podcast.\n"
            "Return ONLY valid JSON with keys: answer_zh (string, 2-4 sentences), key_takeaway (string, 1 short sentence)."
        )
        parsed = call_llm_json(prompt, max_tokens=600, temperature=0.3)
        if not parsed or not parsed.get("answer_zh"):
            raise RuntimeError("主播答疑暂时不可用，请稍后重试")
        return {
            "answer_zh": str(parsed.get("answer_zh") or "").strip(),
            "key_takeaway": str(parsed.get("key_takeaway") or "").strip(),
        }

    async def _synthesize_turn(self, text: str, speaker: str, lang: str = "en") -> bytes:
        effective_lang = "zh" if (lang == "zh" or len(re.findall(r"[\u4e00-\u9fff]", text or "")) >= 4) else "en"
        if self.speech_service is not None:
            try:
                data = await self.speech_service.synthesize(
                    text=text, voice=speaker, lang=effective_lang, use_cache=False
                )
                if data and len(data) > 300:
                    return data
            except Exception as exc:
                logger.warning("Primary speech_service failed for dialogue turn, trying ciga-tts: %s", exc)
        if effective_lang == "zh":
            ciga_voice = "uncle_fu" if speaker == "jack" else "serena"
        else:
            ciga_voice = "ryan" if speaker == "jack" else "serena"
        return await self.synthesize_ciga_tts(text=text, voice=ciga_voice)

    @staticmethod
    def _probe_audio_duration_ms(file_path: Path, fallback_text: str = "") -> int:
        try:
            proc = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    str(file_path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                sec = float(proc.stdout.strip())
                if sec > 0:
                    return max(800, int(round(sec * 1000)))
        except Exception:
            pass
        words = max(len((fallback_text or "").split()), 4)
        return int(words * 420)

    @classmethod
    def _concat_mp3_chunks_with_timings(
        cls,
        chunks: List[bytes],
        turns: List[Dict[str, Any]],
    ) -> Tuple[bytes, List[int]]:
        with tempfile.TemporaryDirectory() as tmpdir:
            list_path = Path(tmpdir) / "concat.txt"
            out_path = Path(tmpdir) / "merged.mp3"
            lines = []
            durations_ms: List[int] = []
            for idx, data in enumerate(chunks):
                p = Path(tmpdir) / f"part_{idx:03d}.mp3"
                p.write_bytes(data)
                text = turns[idx].get("text", "") if idx < len(turns) else ""
                durations_ms.append(cls._probe_audio_duration_ms(p, text))
                lines.append(f"file '{p.as_posix()}'")
            if len(chunks) == 1:
                return chunks[0], durations_ms
            list_path.write_text("\n".join(lines), encoding="utf-8")
            proc = subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(list_path),
                    "-acodec", "libmp3lame", "-b:a", "128k",
                    str(out_path),
                ],
                capture_output=True,
                timeout=60,
            )
            if proc.returncode == 0 and out_path.exists():
                return out_path.read_bytes(), durations_ms
            return b"".join(chunks), durations_ms

    # 2. Shadowing / Read-Aloud Scoring via ciga-asr
    async def score_shadowing(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        reference_text: str,
    ) -> Dict[str, Any]:
        base, key = _omlx_base_and_key()
        if not base or not key:
            raise RuntimeError("oMLX endpoint not configured")

        # Convert webm/m4a/ogg to 16kHz wav if needed for maximum ASR reliability
        import httpx

        wav_bytes = self._ensure_wav_for_asr(audio_bytes, filename)
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=35.0, write=15.0, pool=5.0)) as client:
            resp = await client.post(
                f"{base}/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data={"model": "ciga-asr"},
                files={"file": ("recording.wav", wav_bytes, "audio/wav")},
            )
        if resp.status_code != 200:
            raise RuntimeError(f"ciga-asr failed ({resp.status_code}): {resp.text[:200]}")

        data = resp.json()
        transcript = str(data.get("text") or "").strip()
        return compute_shadowing_diff(reference_text, transcript)

    @staticmethod
    def _ensure_wav_for_asr(audio_bytes: bytes, filename: str) -> bytes:
        if filename.lower().endswith(".wav") and audio_bytes[:4] == b"RIFF":
            return audio_bytes
        with tempfile.TemporaryDirectory() as tmpdir:
            ext = Path(filename).suffix or ".webm"
            in_path = Path(tmpdir) / f"in{ext}"
            out_path = Path(tmpdir) / "out.wav"
            in_path.write_bytes(audio_bytes)
            proc = subprocess.run(
                ["ffmpeg", "-y", "-i", str(in_path), "-ar", "16000", "-ac", "1", str(out_path)],
                capture_output=True,
                timeout=20,
            )
            if proc.returncode == 0 and out_path.exists():
                return out_path.read_bytes()
        return audio_bytes

    # 3. Bilingual Eyes-Closed Audio Lesson via ciga-tts (Qwen3-TTS)
    async def synthesize_ciga_tts(self, *, text: str, voice: str = "serena") -> bytes:
        base, key = _omlx_base_and_key()
        if not base or not key:
            raise RuntimeError("oMLX endpoint not configured")

        cache_key = hashlib.sha256(f"ciga_tts:{voice}:{text}".encode("utf-8")).hexdigest()
        cache_file = self.bilingual_dir / f"{cache_key}.mp3"
        if cache_file.exists() and cache_file.stat().st_size > 500:
            return cache_file.read_bytes()

        import httpx

        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=45.0, write=15.0, pool=5.0)) as client:
            resp = await client.post(
                f"{base}/audio/speech",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": "ciga-tts",
                    "input": text[:1500],
                    "voice": voice,
                    "response_format": "mp3",
                },
            )
        if resp.status_code != 200 or len(resp.content) < 300:
            raise RuntimeError(f"ciga-tts failed ({resp.status_code}): {resp.text[:200]}")

        cache_file.write_bytes(resp.content)
        return resp.content

    async def synthesize_bilingual_lesson(
        self,
        *,
        sentence: str,
        translation_zh: str = "",
        grammar_structure: str = "",
        voice: str = "serena",
    ) -> bytes:
        parts = [f"英文原句：{sentence.strip()}"]
        if translation_zh.strip():
            parts.append(f"中文意思是：{translation_zh.strip()}")
        if grammar_structure.strip():
            parts.append(f"语法要点：{grammar_structure.strip()[:260]}")
        script = " ".join(parts)
        return await self.synthesize_ciga_tts(text=script, voice=voice)

    # 4. Cross-Lingual Semantic Search & Deduplication via ciga-embedding + ciga-rerank
    async def get_embeddings(self, texts: List[str]) -> Optional[List[List[float]]]:
        base, key = _omlx_base_and_key()
        if not base or not key or not texts:
            return None
        import httpx

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(connect=4.0, read=25.0, write=10.0, pool=5.0)) as client:
                resp = await client.post(
                    f"{base}/embeddings",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={"model": "ciga-embedding", "input": [t[:1000] for t in texts]},
                )
            if resp.status_code == 200:
                items = resp.json().get("data") or []
                return [item["embedding"] for item in items]
        except Exception as exc:
            logger.warning("ciga-embedding unavailable: %s", exc)
        return None

    async def semantic_rerank(
        self,
        *,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        base, key = _omlx_base_and_key()
        if not documents:
            return []
        if not base or not key:
            return documents[:top_k]

        # Pre-filter with ciga-embedding if > 40 documents
        candidates = documents
        if len(documents) > 40:
            doc_texts = [d["search_text"] for d in documents]
            embs = await self.get_embeddings([query] + doc_texts)
            if embs and len(embs) == len(documents) + 1:
                q_vec = embs[0]
                scored = [
                    (_cosine_sim(q_vec, embs[i + 1]), documents[i])
                    for i in range(len(documents))
                ]
                scored.sort(key=lambda x: x[0], reverse=True)
                candidates = [item for _, item in scored[:30]]

        import httpx

        # Precision rerank with ciga-rerank
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(connect=4.0, read=20.0, write=10.0, pool=5.0)) as client:
                resp = await client.post(
                    f"{base}/rerank",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={
                        "model": "ciga-rerank",
                        "query": query,
                        "documents": [c["search_text"][:800] for c in candidates],
                    },
                )
            if resp.status_code == 200:
                results = resp.json().get("results") or []
                ranked: List[Dict[str, Any]] = []
                for item in results:
                    idx = item.get("index")
                    score = float(item.get("relevance_score") or 0.0)
                    if idx is not None and 0 <= idx < len(candidates):
                        doc = dict(candidates[idx])
                        doc.pop("search_text", None)
                        doc["relevance_score"] = round(score, 4)
                        ranked.append(doc)
                ranked.sort(key=lambda x: x["relevance_score"], reverse=True)
                return ranked[:top_k]
        except Exception as exc:
            logger.warning("ciga-rerank unavailable, returning unranked candidates: %s", exc)

        fallback = []
        for c in candidates[:top_k]:
            d = dict(c)
            d.pop("search_text", None)
            d["relevance_score"] = 0.0
            fallback.append(d)
        return fallback

    # 5. Photo / Screenshot OCR to Study Article via ciga-vision
    async def extract_text_from_image(
        self,
        *,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
    ) -> Dict[str, Any]:
        base, key = _omlx_base_and_key()
        if not base or not key:
            raise RuntimeError("oMLX endpoint not configured")

        b64 = base64.b64encode(image_bytes).decode("ascii")
        data_url = f"data:{mime_type};base64,{b64}"
        prompt = (
            "Extract all readable English article/book/post text from this image cleanly (fix line breaks, ignore UI chrome/page numbers).\n"
            "Return ONLY valid JSON with keys:\n"
            "- title (string: concise English title)\n"
            "- english_text (string: clean extracted English prose)\n"
            "- summary_zh (string: 1-2 sentence Simplified Chinese summary)\n"
            "- sentences (array of strings: clean English sentences split for intensive study)"
        )
        import httpx
        from backend.nlp.openai_client import parse_llm_json

        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=45.0, write=20.0, pool=5.0)) as client:
            resp = await client.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": "ciga-vision",
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": data_url}},
                            ],
                        }
                    ],
                    "temperature": 0.1,
                    "max_tokens": 1800,
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )
        if resp.status_code != 200:
            raise RuntimeError(f"ciga-vision failed ({resp.status_code}): {resp.text[:200]}")

        content = (
            ((resp.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        ).strip()
        parsed = parse_llm_json(content)
        if not parsed or not str(parsed.get("english_text") or "").strip():
            raise RuntimeError("未能从图片中提取到有效英文内容")

        english_text = str(parsed.get("english_text") or "").strip()
        sentences = parsed.get("sentences")
        if not isinstance(sentences, list) or not sentences:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", english_text) if s.strip()]

        return {
            "title": str(parsed.get("title") or "拍照精读导入").strip(),
            "english_text": english_text,
            "summary_zh": str(parsed.get("summary_zh") or "").strip(),
            "sentences": [str(s).strip() for s in sentences if str(s).strip()],
        }
