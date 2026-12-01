<template>
  <div class="learning-hub-page">
    <van-nav-bar title="分级精读与生词本" left-arrow @click-left="$router.back()" />

    <!-- 阅读等级卡 -->
    <div class="section-card level-card">
      <div>
        <div class="level-title">当前英语阅读等级</div>
        <div class="level-badge">{{ profile.reading_level || 'B1' }}</div>
        <div v-if="profile.score !== null" class="level-sub">
          最近测评得分：{{ profile.score }} 分
        </div>
      </div>
      <van-button size="small" type="primary" @click="openLevelTest">
        {{ profile.score !== null ? '重新测评' : '开始等级测试' }}
      </van-button>
    </div>

    <van-tabs v-model:active="activeTab">
      <!-- Tab 1: 文章分级精读与难点句解析 -->
      <van-tab v-if="articleId" title="文章精读" name="study">
        <div class="section-card">
          <div class="sub-title">
            超纲生词推荐（高于 {{ highlights.reading_level || profile.reading_level }}）
          </div>
          <div class="word-chips">
            <van-tag
              v-for="item in highlights.highlighted_words"
              :key="item.word"
              type="primary"
              plain
              size="medium"
              class="word-chip"
              @click="saveWord(item.word, item.cefr_level)"
            >
              + {{ item.word }} ({{ item.cefr_level }})
            </van-tag>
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
              <span>#{{ idx + 1 }}</span>
              <van-tag v-if="hardSentenceSet.has(idx)" type="warning" plain>难点句</van-tag>
            </div>
            <p class="sentence-text">{{ sent }}</p>
            <div class="sentence-actions">
              <van-button size="mini" type="primary" plain @click="explainSentence(idx, sent)">
                ✨ 语法精讲
              </van-button>
            </div>
          </div>
        </div>
      </van-tab>

      <!-- Tab 2: 生词本 & 闪卡复习 -->
      <van-tab title="生词本复习" name="vocab">
        <div class="vocab-toolbar">
          <van-switch v-model="dueOnly" size="20px" @change="loadVocab" />
          <span>仅显示待复习 ({{ vocabItems.length }})</span>
        </div>

        <van-empty v-if="vocabItems.length === 0" description="暂无待复习生词，在精读中点击单词即可收藏" />

        <div v-else class="vocab-list">
          <div v-for="item in vocabItems" :key="item.id" class="section-card vocab-card">
            <div class="vocab-head">
              <strong>{{ item.word }}</strong>
              <van-tag type="primary" plain>{{ item.cefr_level || 'B1' }}</van-tag>
              <span class="mastery">熟练度 {{ item.mastery_level }}/5</span>
            </div>
            <p v-if="item.definition_zh" class="vocab-def">{{ item.definition_zh }}</p>
            <p v-if="item.context_sentence" class="vocab-ctx">“{{ item.context_sentence }}”</p>
            <div class="review-actions">
              <van-button size="mini" type="danger" plain @click="submitReview(item.id, 1)">不认识</van-button>
              <van-button size="mini" type="warning" plain @click="submitReview(item.id, 3)">模糊</van-button>
              <van-button size="mini" type="success" plain @click="submitReview(item.id, 5)">已掌握</van-button>
            </div>
          </div>
        </div>
      </van-tab>
    </van-tabs>

    <!-- 等级测试弹窗 -->
    <van-popup v-model:show="showTestPopup" position="bottom" round style="max-height: 85vh; padding: 16px; overflow-y: auto;">
      <h3>CEFR 英语阅读等级快测</h3>
      <div v-for="(q, qIdx) in testQuestions" :key="q.id" class="question-block">
        <p class="q-prompt">{{ qIdx + 1 }}. [{{ q.level }}] {{ q.prompt }}</p>
        <van-radio-group v-model="testAnswers[q.id]">
          <van-radio v-for="(opt, oIdx) in q.options" :key="oIdx" :name="oIdx" class="q-option">
            {{ opt }}
          </van-radio>
        </van-radio-group>
      </div>
      <van-button block type="primary" @click="finishLevelTest">提交测评</van-button>
    </van-popup>

    <!-- 语法精讲弹窗 -->
    <van-popup v-model:show="showAnalysisPopup" position="bottom" round style="max-height: 75vh; padding: 16px; overflow-y: auto;">
      <h3>✨ 句子语法与词汇精讲（{{ activeAnalysis?.reading_level }}）</h3>
      <div v-if="activeAnalysis?.analysis">
        <p><strong>译文：</strong>{{ activeAnalysis.analysis.translation_zh }}</p>
        <p><strong>句法结构：</strong>{{ activeAnalysis.analysis.grammar_structure }}</p>
        <div v-if="activeAnalysis.analysis.clause_breakdown?.length">
          <strong>分句拆解：</strong>
          <ul>
            <li v-for="(c, i) in activeAnalysis.analysis.clause_breakdown" :key="i">{{ c }}</li>
          </ul>
        </div>
        <div v-if="activeAnalysis.analysis.key_vocabulary?.length">
          <strong>核心词汇：</strong>
          <div class="word-chips">
            <van-tag
              v-for="kw in activeAnalysis.analysis.key_vocabulary"
              :key="kw.word"
              type="primary"
              plain
              @click="saveWord(kw.word, kw.cefr_level, kw.meaning_zh)"
            >
              + {{ kw.word }} ({{ kw.cefr_level }}) {{ kw.meaning_zh }}
            </van-tag>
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
  background: #f7f8fa;
  padding-bottom: 80px;
}
.section-card {
  margin: 12px;
  padding: 14px;
  background: #fff;
  border-radius: 12px;
}
.level-card {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.level-title {
  font-size: 12px;
  color: #666;
}
.level-badge {
  font-size: 24px;
  font-weight: 700;
  color: #1989fa;
}
.level-sub {
  font-size: 12px;
  color: #888;
}
.sub-title {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 8px;
}
.word-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.word-chip {
  cursor: pointer;
}
.sentence-list {
  padding: 0 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.sentence-card {
  background: #fff;
  padding: 12px;
  border-radius: 10px;
}
.sentence-card.is-hard {
  border-left: 3px solid #ff976a;
}
.sentence-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #888;
}
.sentence-text {
  margin: 6px 0 8px;
  line-height: 1.5;
}
.vocab-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px 0;
  font-size: 13px;
}
.vocab-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.mastery {
  margin-left: auto;
  font-size: 12px;
  color: #888;
}
.vocab-ctx {
  font-size: 12px;
  color: #666;
  margin: 6px 0;
}
.review-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.question-block {
  margin-bottom: 16px;
}
.q-prompt {
  font-weight: 600;
  margin-bottom: 8px;
}
.q-option {
  margin-bottom: 6px;
}
</style>
