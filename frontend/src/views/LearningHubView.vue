<template>
  <div class="learning-hub-page" :class="{ 'is-desktop': isDesktop }">
    <van-nav-bar
      v-if="!isDesktop"
      title="分级精读与生词本"
      left-arrow
      fixed
      placeholder
      safe-area-inset-top
      @click-left="$router.back()"
    />

    <header v-else class="desktop-page-header">
      <div>
        <h1 class="desktop-page-title">分级精读与生词本</h1>
        <p class="desktop-page-sub">按 CEFR 阅读等级自动标注超纲词 · AI 逐句语法精讲 · SM-2 间隔重复复习</p>
      </div>
    </header>

    <div class="learning-shell">
      <!-- 阅读等级卡 -->
      <div class="section-card level-card">
        <div>
          <div class="level-title">当前英语阅读等级</div>
          <div class="level-badge">{{ profile.reading_level || 'B1' }}</div>
          <div v-if="profile.score !== null" class="level-sub">
            最近测评得分：{{ profile.score }} 分
          </div>
        </div>
        <van-button round size="small" type="primary" class="level-btn" @click="openLevelTest">
          {{ profile.score !== null ? '重新测评' : '开始等级测试' }}
        </van-button>
      </div>

      <van-tabs
        v-model:active="activeTab"
        :sticky="!isDesktop"
        :offset-top="stickyOffsetTop"
        :swipeable="!isDesktop"
        color="#c75b39"
        title-active-color="#172130"
        title-inactive-color="rgba(23, 33, 48, 0.56)"
        background="var(--readaria-paper)"
        class="editorial-tabs"
      >
      <!-- Tab 1: 文章分级精读与难点句解析 -->
      <van-tab v-if="articleId" title="文章精读" name="study">
        <div class="section-card">
          <div class="sub-title">
            超纲生词推荐（高于 {{ highlights.reading_level || profile.reading_level }}）
          </div>
          <div class="word-chips">
            <button
              v-for="item in highlights.highlighted_words"
              :key="item.word"
              type="button"
              class="word-chip"
              @click="saveWord(item.word, item.cefr_level)"
            >
              + {{ item.word }} <span class="chip-level">{{ item.cefr_level }}</span>
            </button>
          </div>
        </div>

        <div class="sentence-list">
          <div
            v-for="(sent, idx) in highlights.sentences"
            :key="idx"
            class="sentence-card"
            :class="{ 'is-hard': hardSentenceSet.has(idx) }"
          >
            <div class="sentence-meta">
              <span class="sent-idx">#{{ idx + 1 }}</span>
              <span v-if="hardSentenceSet.has(idx)" class="hard-badge">难点句</span>
            </div>
            <p class="sentence-text">{{ sent }}</p>
            <div class="sentence-actions">
              <button
                type="button"
                class="explain-btn"
                @click="explainSentence(idx, sent)"
              >
                ✨ 语法精讲
              </button>
            </div>
          </div>
        </div>
      </van-tab>

      <!-- Tab 2: 生词本 & 闪卡复习 -->
      <van-tab title="生词本复习" name="vocab">
        <div class="vocab-toolbar">
          <van-switch v-model="dueOnly" size="22px" active-color="#c75b39" @change="loadVocab" />
          <span>仅显示待复习 ({{ vocabItems.length }})</span>
        </div>

        <van-empty v-if="vocabItems.length === 0" description="暂无待复习生词，在精读中点击单词即可收藏" />

        <div v-else class="vocab-list">
          <div v-for="item in vocabItems" :key="item.id" class="section-card vocab-card">
            <div class="vocab-head">
              <strong class="vocab-word">{{ item.word }}</strong>
              <span class="level-tag">{{ item.cefr_level || 'B1' }}</span>
              <span class="mastery">熟练度 {{ item.mastery_level }}/5</span>
            </div>
            <p v-if="item.definition_zh" class="vocab-def">{{ item.definition_zh }}</p>
            <p v-if="item.context_sentence" class="vocab-ctx">“{{ item.context_sentence }}”</p>
            <div class="review-actions">
              <button type="button" class="review-btn danger" @click="submitReview(item.id, 1)">
                不认识
              </button>
              <button type="button" class="review-btn warn" @click="submitReview(item.id, 3)">
                模糊
              </button>
              <button type="button" class="review-btn ok" @click="submitReview(item.id, 5)">
                已掌握
              </button>
            </div>
          </div>
        </div>
      </van-tab>
    </van-tabs>
    </div>

    <!-- 等级测试弹窗（手机底部抽屉 / 平板与桌面居中对话框） -->
    <van-popup
      v-model:show="showTestPopup"
      :position="isMobile ? 'bottom' : 'center'"
      round
      safe-area-inset-bottom
      :class="isMobile ? 'sheet-popup' : 'sheet-popup responsive-center-popup'"
    >
      <div class="sheet-wrap">
        <div v-if="isMobile" class="sheet-handle"></div>
        <div class="sheet-header">
          <h3>CEFR 英语阅读等级快测</h3>
          <van-icon name="cross" size="18" @click="showTestPopup = false" />
        </div>
        <div class="sheet-body">
          <div v-for="(q, qIdx) in testQuestions" :key="q.id" class="question-block">
            <p class="q-prompt">{{ qIdx + 1 }}. [{{ q.level }}] {{ q.prompt }}</p>
            <van-radio-group v-model="testAnswers[q.id]">
              <van-radio v-for="(opt, oIdx) in q.options" :key="oIdx" :name="oIdx" class="q-option">
                {{ opt }}
              </van-radio>
            </van-radio-group>
          </div>
        </div>
        <van-button block round type="primary" class="submit-btn" @click="finishLevelTest">
          提交测评
        </van-button>
      </div>
    </van-popup>

    <!-- 语法精讲弹窗（手机底部抽屉 / 平板与桌面居中对话框） -->
    <van-popup
      v-model:show="showAnalysisPopup"
      :position="isMobile ? 'bottom' : 'center'"
      round
      safe-area-inset-bottom
      :class="isMobile ? 'sheet-popup' : 'sheet-popup responsive-center-popup'"
    >
      <div class="sheet-wrap">
        <div v-if="isMobile" class="sheet-handle"></div>
        <div class="sheet-header">
          <h3>✨ 句子语法与词汇精讲（{{ activeAnalysis?.reading_level }}）</h3>
          <van-icon name="cross" size="18" @click="showAnalysisPopup = false" />
        </div>
        <div v-if="activeAnalysis?.analysis" class="sheet-body analysis-body">
          <p><strong>译文：</strong>{{ activeAnalysis.analysis.translation_zh }}</p>
          <p><strong>句法结构：</strong>{{ activeAnalysis.analysis.grammar_structure }}</p>
          <div v-if="activeAnalysis.analysis.clause_breakdown?.length" class="analysis-section">
            <strong>分句拆解：</strong>
            <ul>
              <li v-for="(c, i) in activeAnalysis.analysis.clause_breakdown" :key="i">{{ c }}</li>
            </ul>
          </div>
          <div v-if="activeAnalysis.analysis.key_vocabulary?.length" class="analysis-section">
            <strong>核心词汇（点击收藏）：</strong>
            <div class="word-chips">
              <button
                v-for="kw in activeAnalysis.analysis.key_vocabulary"
                :key="kw.word"
                type="button"
                class="word-chip"
                @click="saveWord(kw.word, kw.cefr_level, kw.meaning_zh)"
              >
                + {{ kw.word }} ({{ kw.cefr_level }}) {{ kw.meaning_zh }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { showToast } from 'vant'
import { useBreakpoint } from '@/composables/useBreakpoint'
import {
  addVocab,
  analyzeSentence,
  getArticleHighlights,
  getLearningProfile,
  getLevelTest,
  listVocab,
  reviewVocab,
  submitLevelTest
} from '@/api/learning'

const route = useRoute()
const { isMobile, isDesktop } = useBreakpoint()
const stickyOffsetTop = computed(() => {
  const nav = typeof document !== 'undefined' ? document.querySelector('.learning-hub-page .van-nav-bar') : null
  return nav ? Math.round(nav.getBoundingClientRect().height) : 46
})
const articleId = computed(() => (route.query.articleId ? Number(route.query.articleId) : null))
const activeTab = ref(articleId.value ? 'study' : 'vocab')

const profile = ref({ reading_level: 'B1', score: null })
const highlights = ref({ sentences: [], highlighted_words: [], hard_sentence_indices: [] })
const vocabItems = ref([])
const dueOnly = ref(false)

const showTestPopup = ref(false)
const testQuestions = ref([])
const testAnswers = ref({})

const showAnalysisPopup = ref(false)
const activeAnalysis = ref(null)

const hardSentenceSet = computed(() => new Set(highlights.value.hard_sentence_indices || []))

async function loadProfileAndStudy() {
  try {
    const pRes = await getLearningProfile()
    profile.value = pRes?.data || pRes
  } catch {
    // ignore
  }
  if (articleId.value) {
    try {
      const hRes = await getArticleHighlights(articleId.value)
      highlights.value = hRes?.data || hRes
    } catch {
      showToast('加载精读信息失败')
    }
  }
}

async function loadVocab() {
  try {
    const res = await listVocab(dueOnly.value)
    const data = res?.data || res
    vocabItems.value = data?.items || []
  } catch {
    showToast('加载生词本失败')
  }
}

async function openLevelTest() {
  const res = await getLevelTest()
  const data = res?.data || res
  testQuestions.value = data?.questions || []
  testAnswers.value = {}
  showTestPopup.value = true
}

async function finishLevelTest() {
  const res = await submitLevelTest(testAnswers.value)
  const data = res?.data || res
  profile.value = { reading_level: data.reading_level, score: data.score }
  showTestPopup.value = false
  showToast(`测评完成：你的等级为 ${data.reading_level}`)
  if (articleId.value) {
    await loadProfileAndStudy()
  }
}

async function saveWord(word, cefrLevel, defZh = null, sentenceIndex = null, contextSentence = null) {
  await addVocab({
    word,
    cefr_level: cefrLevel,
    definition_zh: defZh,
    article_id: articleId.value,
    sentence_index: sentenceIndex,
    context_sentence: contextSentence
  })
  showToast(`已收藏生词：${word}`)
  await loadVocab()
}

async function explainSentence(index, sentenceText) {
  try {
    const res = await analyzeSentence(articleId.value, {
      sentenceIndex: index,
      sentenceText,
      readingLevel: profile.value.reading_level
    })
    activeAnalysis.value = res?.data || res
    showAnalysisPopup.value = true
  } catch {
    showToast('句子精讲失败')
  }
}

async function submitReview(vocabId, quality) {
  await reviewVocab(vocabId, quality)
  showToast('已更新复习计划')
  await loadVocab()
}

onMounted(async () => {
  await Promise.all([loadProfileAndStudy(), loadVocab()])
})
</script>

<style scoped>
.learning-hub-page {
  min-height: 100vh;
  min-height: 100dvh;
  background: var(--readaria-paper);
  padding-bottom: calc(96px + env(safe-area-inset-bottom, 0px));
  color: var(--readaria-ink);
}

.editorial-tabs :deep(.van-tabs__wrap) {
  border-bottom: 1px solid var(--readaria-border);
}

.section-card {
  margin: 12px 14px;
  padding: 16px;
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
  border-radius: 18px;
  box-shadow: 0 4px 14px rgba(64, 45, 31, 0.04);
}

.level-card {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.level-title {
  font-size: 12px;
  color: var(--readaria-muted);
}

.level-badge {
  font-family: var(--readaria-serif);
  font-size: 28px;
  font-weight: 700;
  line-height: 1.2;
  color: var(--readaria-accent);
}

.level-sub {
  font-size: 12px;
  color: var(--readaria-muted);
}

.level-btn {
  min-height: 40px;
  padding: 0 16px;
  flex-shrink: 0;
}

.sub-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--readaria-ink);
  margin-bottom: 10px;
}

.word-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.word-chip {
  min-height: 36px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid rgba(199, 91, 57, 0.3);
  background: rgba(199, 91, 57, 0.07);
  color: var(--readaria-ink);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  transition: transform 0.12s ease, background 0.15s ease;
}

.word-chip:active {
  transform: scale(0.96);
  background: rgba(199, 91, 57, 0.16);
}

.chip-level {
  font-size: 11px;
  color: var(--readaria-accent);
  font-weight: 700;
}

.sentence-list {
  padding: 0 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sentence-card {
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
  padding: 15px;
  border-radius: 16px;
}

.sentence-card.is-hard {
  border-left: 4px solid var(--readaria-accent);
}

.sentence-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--readaria-muted);
}

.sent-idx {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

.hard-badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--readaria-accent-soft);
  color: var(--readaria-accent);
  font-size: 11px;
  font-weight: 600;
}

.sentence-text {
  margin: 8px 0 12px;
  font-family: var(--readaria-serif);
  font-size: 16px;
  line-height: 1.55;
  color: var(--readaria-ink);
}

.explain-btn {
  min-height: 38px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-paper);
  color: var(--readaria-navy);
  font-size: 13px;
  font-weight: 600;
}

.explain-btn:active {
  background: var(--readaria-stone);
}

.vocab-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px 4px;
  font-size: 13px;
  color: var(--readaria-muted);
}

.vocab-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.vocab-word {
  font-family: var(--readaria-serif);
  font-size: 18px;
  color: var(--readaria-ink);
}

.level-tag {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--readaria-accent-soft);
  color: var(--readaria-accent);
  font-size: 11px;
  font-weight: 700;
}

.mastery {
  margin-left: auto;
  font-size: 12px;
  color: var(--readaria-muted);
  font-variant-numeric: tabular-nums;
}

.vocab-def {
  font-size: 14px;
  color: var(--readaria-ink);
  margin: 4px 0;
}

.vocab-ctx {
  font-size: 13px;
  line-height: 1.5;
  color: var(--readaria-muted);
  margin: 6px 0 12px;
}

.review-actions {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.review-btn {
  height: 42px;
  border-radius: 12px;
  font-size: 13px;
  font-weight: 600;
  border: 1px solid transparent;
  transition: transform 0.12s ease;
}

.review-btn:active {
  transform: scale(0.96);
}

.review-btn.danger {
  background: rgba(214, 69, 69, 0.1);
  border-color: rgba(214, 69, 69, 0.28);
  color: #b83232;
}

.review-btn.warn {
  background: rgba(199, 91, 57, 0.1);
  border-color: rgba(199, 91, 57, 0.3);
  color: #b55333;
}

.review-btn.ok {
  background: rgba(27, 41, 58, 0.08);
  border-color: rgba(27, 41, 58, 0.24);
  color: var(--readaria-navy);
}

/* 底部抽屉 */
.sheet-wrap {
  max-height: 82dvh;
  display: flex;
  flex-direction: column;
  padding: 10px 18px 20px;
  background: var(--readaria-surface);
}

.sheet-handle {
  width: 36px;
  height: 4px;
  border-radius: 999px;
  background: rgba(23, 33, 48, 0.16);
  margin: 0 auto 12px;
  flex-shrink: 0;
}

.sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  flex-shrink: 0;
}

.sheet-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--readaria-ink);
}

.sheet-body {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  padding-bottom: 12px;
}

.analysis-body p {
  margin: 0 0 10px;
  line-height: 1.6;
}

.analysis-section {
  margin-top: 12px;
}

.analysis-section ul {
  margin: 6px 0 0;
  padding-left: 18px;
  line-height: 1.6;
}

.question-block {
  margin-bottom: 18px;
}

.q-prompt {
  font-weight: 600;
  line-height: 1.45;
  margin: 0 0 10px;
}

.q-option {
  min-height: 42px;
  padding: 6px 0;
}

.submit-btn {
  min-height: 46px;
  margin-top: 8px;
  flex-shrink: 0;
}

.desktop-page-header {
  max-width: 1120px;
  margin: 0 auto;
  padding: 28px 24px 8px;
}

.desktop-page-title {
  margin: 0;
  font-family: var(--readaria-serif);
  font-size: 28px;
  font-weight: 700;
  color: var(--readaria-ink);
}

.desktop-page-sub {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--readaria-muted);
}

.learning-shell {
  width: 100%;
  margin: 0 auto;
}

@media (min-width: 640px) {
  .learning-shell {
    max-width: 840px;
    padding: 0 16px;
  }

  .vocab-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    padding: 12px 14px 28px;
  }

  .vocab-list .section-card {
    margin: 0;
    display: flex;
    flex-direction: column;
  }

  .vocab-list .review-actions {
    margin-top: auto;
  }

  .sheet-wrap {
    width: min(600px, 90vw);
    max-height: 80dvh;
    padding: 22px 24px 24px;
  }
}

@media (min-width: 1024px) {
  .learning-hub-page {
    padding-bottom: 96px;
  }

  .learning-shell {
    max-width: 1120px;
    padding: 0 24px;
  }

  .sentence-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
    padding: 8px 0 24px;
  }

  .sentence-card {
    display: flex;
    flex-direction: column;
  }

  .sentence-actions {
    margin-top: auto;
  }

  .vocab-list {
    padding: 12px 0 28px;
  }
}

@media (min-width: 1360px) {
  .vocab-list {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>
