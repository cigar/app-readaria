-- BlinkCast x Readaria: Daily Curated Topics, Multi-Voice Timings, Playback Mode, Level Test, Vocab & Grammar Analysis
-- Migration: 2026_11_30_blinkcast_learning_features.sql

BEGIN;

-- 1. Daily curated articles (5 topics x 10 articles/day)
CREATE TABLE IF NOT EXISTS daily_curated_issues (
    id SERIAL PRIMARY KEY,
    issue_date DATE NOT NULL,
    topic VARCHAR(32) NOT NULL,
    article_id INTEGER NOT NULL REFERENCES global_articles(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL DEFAULT 1,
    quality_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(issue_date, topic, article_id)
);

CREATE INDEX IF NOT EXISTS idx_daily_curated_date_topic
    ON daily_curated_issues(issue_date DESC, topic, rank ASC);

-- 2. Sentence-level audio timings per (article_id, voice_id) for seamless voice switching
CREATE TABLE IF NOT EXISTS article_sentence_timings (
    id SERIAL PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES global_articles(id) ON DELETE CASCADE,
    voice_id VARCHAR(120) NOT NULL,
    sentences_json JSONB NOT NULL DEFAULT '[]',
    timings_json JSONB NOT NULL DEFAULT '[]',
    audio_path TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(article_id, voice_id)
);

CREATE INDEX IF NOT EXISTS idx_article_sentence_timings_lookup
    ON article_sentence_timings(article_id, voice_id);

-- 3. Playback mode on user_playback_state: sequential | single_once | single_loop
ALTER TABLE user_playback_state
    ADD COLUMN IF NOT EXISTS play_mode VARCHAR(20) NOT NULL DEFAULT 'sequential';

-- 4. User English reading level (CEFR: A2, B1, B2, C1, C2)
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS english_level VARCHAR(16) DEFAULT NULL;
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS english_level_score INTEGER DEFAULT NULL;
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS english_level_tested_at TIMESTAMP WITH TIME ZONE DEFAULT NULL;

-- 5. User vocabulary notebook with SRS fields and original sentence context
CREATE TABLE IF NOT EXISTS user_vocab_items (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    word VARCHAR(128) NOT NULL,
    lemma VARCHAR(128),
    phonetic VARCHAR(128),
    definition_zh TEXT,
    definition_en TEXT,
    part_of_speech VARCHAR(32),
    cefr_level VARCHAR(16),
    article_id INTEGER REFERENCES global_articles(id) ON DELETE SET NULL,
    sentence_index INTEGER,
    context_sentence TEXT,
    mastery_level INTEGER NOT NULL DEFAULT 0,
    next_review_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    review_count INTEGER NOT NULL DEFAULT 0,
    ease_factor DOUBLE PRECISION NOT NULL DEFAULT 2.5,
    interval_days INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, word)
);

CREATE INDEX IF NOT EXISTS idx_user_vocab_user_review
    ON user_vocab_items(user_id, next_review_at ASC);

-- 6. Cached AI grammar & vocabulary analysis per (article_id, sentence_index, reading_level)
CREATE TABLE IF NOT EXISTS sentence_grammar_analyses (
    id SERIAL PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES global_articles(id) ON DELETE CASCADE,
    sentence_index INTEGER NOT NULL,
    target_sentence TEXT NOT NULL,
    reading_level VARCHAR(16) NOT NULL DEFAULT 'B1',
    analysis_json JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(article_id, sentence_index, reading_level)
);

CREATE INDEX IF NOT EXISTS idx_sentence_grammar_lookup
    ON sentence_grammar_analyses(article_id, sentence_index, reading_level);

COMMIT;
