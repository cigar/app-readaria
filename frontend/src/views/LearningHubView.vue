<template>
  <div class="learning-hub-page">
    <van-nav-bar
      title="分级精读与生词本"
      left-arrow
      fixed
      placeholder
      @click-left="$router.back()"
    />

    <!-- 阅读等级卡（统一设计系统 AppCard hero + AppButton） -->
    <AppCard variant="hero" class="level-card">
      <div>
        <div class="level-title">当前英语阅读等级</div>
        <div class="level-row">
          <span class="level-badge">{{ profile.reading_level || 'B1' }}</span>
          <span v-if="profile.score !== null" class="level-sub">
            最近测评 {{ profile.score }} 分
          </span>
        </div>
      </div>
      <AppButton variant="primary" size="sm" @click="openLevelTest">
        {{ profile.score !== null ? '重新测评' : '开始等级测试' }}
      </AppButton>
    </AppCard>

    <van-tabs
      v-model:active="activeTab"
      sticky
      :offset-top="46"
      swipeable
      color="var(--readaria-accent)"
      title-active-color="var(--readaria-ink)"
      title-inactive-color="var(--readaria-muted)"
      background="var(--readaria-paper)"
      class="editorial-tabs"
    >
      <!-- Tab 1: 文章分级精读与难点句解析 -->
      <van-tab v-if="articleId" title="文章精读" name="study">
        <div v-if="highlights.highlighted_words?.length" class="section-card">
          <div class="sub-head">
            <span class="sub-title">
              超纲生词推荐（高于 {{ highlights.reading_level || profile.reading_level }}）
            </span>
            <span class="sub-hint">点击收藏</span>
          </div>
          <div class="word-chips">
            <button
              v-for="item in highlights.highlighted_words"
              :key="item.word"
              type="button"
              class="word-chip"
              :class="{ saved: isWordSaved(item.word) }"
              @click="saveWord(item.word, item.cefr_level)"
            >
              <span class="chip-mark">{{ isWordSaved(item.word) ? '✓' : '+' }}</span>
              <span>{{ item.word }}</span>
              <span class="chip-level">{{ item.cefr_level }}</span>
            </button>
          </div>
        </div>

        <div class="sentence-list">
          <div
            v-for="(sent, idx) in highlights.sentences"
            :key="idx"
            :id="`study-sent-${idx}`"
            class="sentence-card"
            :class="{ 'is-hard': hardSentenceSet.has(idx), 'is-focused': focusedSentenceIndex === idx }"
            @click="focusedSentenceIndex = idx"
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
                :disabled="playingSentenceIndex === idx"
                @click.stop="playInlineSentence(idx, sent)"
              >
                <van-loading v-if="playingSentenceIndex === idx" size="14" color="var(--readaria-accent)" />
                <span v-else>🔊</span>
                <span>{{ playingSentenceIndex === idx ? '播放中...' : '原声' }}</span>
              </button>

              <button
                type="button"
                class="explain-btn"
                :disabled="explainingIndex === idx"
                @click.stop="explainSentence(idx, sent)"
              >
                <van-loading v-if="explainingIndex === idx" size="14" color="var(--readaria-accent)" />
                <span v-else>✨</span>
                <span>{{ explainingIndex === idx ? '正在解析...' : '语法精讲' }}</span>
              </button>

              <button
                type="button"
                class="explain-btn shadow-btn"
                :class="{ recording: recordingIndex === idx }"
                :disabled="scoringIndex === idx"
                @click.stop="toggleShadowing(idx, sent)"
              >
                <van-loading v-if="scoringIndex === idx" size="14" color="var(--readaria-accent)" />
                <span v-else>{{ recordingIndex === idx ? '⏹️' : '🎤' }}</span>
                <span>
                  {{ scoringIndex === idx ? '评分中...' : recordingIndex === idx ? '停止并打分' : '跟读打分' }}
                </span>
              </button>
            </div>

            <div v-if="shadowingResults[idx]" class="shadow-result">
              <div class="shadow-score-row">
                <span class="shadow-score-badge">匹配度 {{ shadowingResults[idx].accuracy_score }}%</span>
                <span class="shadow-feedback">{{ shadowingResults[idx].feedback_zh }}</span>
              </div>
              <div class="shadow-words">
                <span
                  v-for="(w, wi) in shadowingResults[idx].word_results"
                  :key="wi"
                  class="shadow-word"
                  :class="w.status"
                >
                  {{ w.word }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </van-tab>

      <!-- Tab 2: 生词本 & 闪卡复习 -->
      <van-tab title="生词本复习" name="vocab">
        <div class="vocab-toolbar">
          <van-switch v-model="dueOnly" size="22px" active-color="var(--readaria-accent)" @change="loadVocab" />
          <span>仅显示待复习 ({{ vocabItems.length }})</span>
        </div>

        <van-empty v-if="vocabItems.length === 0" description="暂无待复习生词，在精读中点击单词即可收藏" />

        <div v-else class="vocab-list">
          <div v-for="item in vocabItems" :key="item.id" class="section-card vocab-card">
            <div class="vocab-head">
              <strong class="vocab-word">{{ item.word }}</strong>
              <span class="level-tag">{{ item.cefr_level || 'B1' }}</span>
              <button
                type="button"
                class="vocab-audio-btn"
                :disabled="playingVocabId === item.id"
                @click="playVocabAudio(item)"
              >
                {{ playingVocabId === item.id ? '⏳' : '🔊 听原句' }}
              </button>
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

      <!-- Tab 3: AI 语义搜索 & 拍照识图导入 (ciga-embedding + ciga-rerank + ciga-vision) -->
      <van-tab title="AI 搜 & 拍照" name="studio">
        <div class="section-card studio-card">
          <div class="sub-title">🔍 跨语言语义搜索（搜中文找英文外刊与生词）</div>
          <div class="semantic-search-row">
            <input
              v-model="semanticQuery"
              type="text"
              class="semantic-input"
              placeholder="例如：芯片出口限制、美联储利率、AI 机器人..."
              @keyup.enter="runSemanticSearch"
            />
            <button
              type="button"
              class="explain-btn semantic-btn"
              :disabled="searchingSemantic || !semanticQuery.trim()"
              @click="runSemanticSearch"
            >
              {{ searchingSemantic ? '检索中...' : '语义搜索' }}
            </button>
          </div>
          <div v-if="semanticResults.length" class="semantic-results">
            <div v-for="item in semanticResults" :key="`${item.type}-${item.id}`" class="semantic-item">
              <div class="semantic-item-head">
                <span class="level-tag">{{ item.type === 'article' ? '外刊' : '生词' }}</span>
                <span class="semantic-source">{{ item.source }}</span>
                <span v-if="item.relevance_score" class="semantic-score">
                  相关度 {{ Math.round(item.relevance_score * 100) }}%
                </span>
              </div>
              <strong class="semantic-title">{{ item.title }}</strong>
              <p v-if="item.summary" class="semantic-summary">{{ item.summary }}</p>
            </div>
          </div>
        </div>

        <div class="section-card studio-card">
          <div class="sub-title">📸 拍照 / 截图一键转精读与双人播客（Qwen4 VLM）</div>
          <label class="vision-upload-label">
            <input
              type="file"
              accept="image/*"
              capture="environment"
              class="vision-file-input"
              @change="handleVisionUpload"
            />
            <span>{{ visionLoading ? '正在识图提取英文正文...' : '选择照片 / 拍摄英文书页或截图' }}</span>
          </label>

          <div v-if="visionResult" class="vision-result">
            <h4 class="vision-title">{{ visionResult.title }}</h4>
            <p v-if="visionResult.summary_zh" class="vision-summary">{{ visionResult.summary_zh }}</p>
            <div class="vision-actions">
              <button
                type="button"
                class="explain-btn"
                :disabled="visionDialogueLoading"
                @click="playVisionDialogue"
              >
                {{ visionDialogueLoading ? '正在生成双人播客...' : '🎙️ 生成双人播客收听' }}
              </button>
            </div>
            <audio v-if="visionDialogueUrl" :src="visionDialogueUrl" controls autoplay class="bilingual-audio" />
            <div class="vision-sentences">
              <p v-for="(s, i) in visionResult.sentences" :key="i" class="vision-sent">
                <strong>#{{ i + 1 }}</strong> {{ s }}
              </p>
            </div>
          </div>
        </div>
      </van-tab>
    </van-tabs>

    <!-- 等级测试弹窗 -->
    <van-popup
      v-model:show="showTestPopup"
      position="bottom"
      round
      safe-area-inset-bottom
      class="sheet-popup"
    >
      <div class="sheet-wrap">
        <div class="sheet-handle"></div>
        <div class="sheet-header">
          <h3>CEFR 英语阅读等级快测</h3>
          <button type="button" class="sheet-close" aria-label="关闭" @click="showTestPopup = false">
            <van-icon name="cross" size="18" />
          </button>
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
        <AppButton variant="primary" block class="submit-btn" @click="finishLevelTest">
          提交测评
        </AppButton>
      </div>
    </van-popup>

    <!-- 语法精讲弹窗（结构化精读卡片） -->
    <van-popup
      v-model:show="showAnalysisPopup"
      position="bottom"
      round
      safe-area-inset-bottom
      class="sheet-popup"
    >
      <div class="sheet-wrap">
        <div class="sheet-handle"></div>
        <div class="sheet-header">
          <div class="sheet-title-group">
            <h3>语法与词汇精讲</h3>
            <span v-if="activeAnalysis?.reading_level" class="sheet-level-pill">
              {{ activeAnalysis.reading_level }}
            </span>
          </div>
          <button type="button" class="sheet-close" aria-label="关闭" @click="showAnalysisPopup = false">
            <van-icon name="cross" size="18" />
          </button>
        </div>

        <div v-if="activeAnalysis?.analysis" class="sheet-body analysis-body">
          <!-- 原句回显，方便对照 -->
          <blockquote v-if="activeSentenceText" class="orig-sentence-quote">
            {{ activeSentenceText }}
          </blockquote>

          <!-- 闭眼双语精讲音频（Qwen3-TTS 中英混读） -->
          <div class="bilingual-lesson-bar">
            <button
              type="button"
              class="explain-btn bilingual-btn"
              :disabled="bilingualLoading"
              @click="playBilingualLesson"
            >
              <van-loading v-if="bilingualLoading" size="14" color="var(--readaria-accent)" />
              <span v-else>🔊</span>
              <span>{{ bilingualLoading ? '正在合成双语精讲...' : '闭眼听中英双语精讲' }}</span>
            </button>
            <audio
              v-if="bilingualAudioUrl"
              :src="bilingualAudioUrl"
              controls
              autoplay
              class="bilingual-audio"
            />
          </div>

          <!-- 译文卡 -->
          <section class="analysis-card analysis-card--tint">
            <span class="analysis-kicker">中文译文</span>
            <p class="analysis-translation">{{ activeAnalysis.analysis.translation_zh }}</p>
          </section>

          <!-- 句法结构 -->
          <section class="analysis-card">
            <span class="analysis-kicker">句法结构</span>
            <p class="analysis-prose">{{ activeAnalysis.analysis.grammar_structure }}</p>
          </section>

          <!-- 分句拆解：编号步骤条 -->
          <section v-if="activeAnalysis.analysis.clause_breakdown?.length" class="analysis-card">
            <span class="analysis-kicker">分句拆解</span>
            <ol class="clause-list">
              <li
                v-for="(c, i) in activeAnalysis.analysis.clause_breakdown"
                :key="i"
                class="clause-item"
              >
                <span class="clause-num">{{ String(i + 1).padStart(2, '0') }}</span>
                <span class="clause-text">{{ c }}</span>
              </li>
            </ol>
          </section>

          <!-- 核心词汇：独立交互行（单词 + 等级 + 释义 + 一键收藏状态） -->
          <section v-if="activeAnalysis.analysis.key_vocabulary?.length" class="analysis-card">
            <span class="analysis-kicker">核心词汇</span>
            <div class="vocab-rows">
              <div
                v-for="kw in activeAnalysis.analysis.key_vocabulary"
                :key="kw.word"
                class="vocab-row"
              >
                <div class="vocab-row-info">
                  <div class="vocab-row-top">
                    <strong class="vocab-row-word">{{ kw.word }}</strong>
                    <span class="level-tag">{{ kw.cefr_level }}</span>
                  </div>
                  <span class="vocab-row-meaning">{{ kw.meaning_zh }}</span>
                </div>
                <button
                  type="button"
                  class="vocab-save-btn"
                  :class="{ saved: isWordSaved(kw.word) }"
                  @click="saveWord(kw.word, kw.cefr_level, kw.meaning_zh, activeSentenceIndex, activeSentenceText)"
                >
                  {{ isWordSaved(kw.word) ? '✓ 已收藏' : '+ 收藏' }}
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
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
import {
  fetchBilingualLessonAudio,
  generateDialoguePodcast,
  recordStudyActivity,
  scoreShadowing,
  semanticSearch,
  speakSentenceAudio,
  visionImportImage
} from '@/api/omlx'
import { isTypingTarget } from '@/utils/keyboard'
import { activateAudioSource, registerAudioSource, unlockAudioElement } from '@/composables/useAudioCoordinator'
import { AppCard, AppButton } from '@/components/ui'

const route = useRoute()
const articleId = computed(() => (route.query.articleId ? Number(route.query.articleId) : null))
const activeTab = ref(articleId.value ? 'study' : 'vocab')

const profile = ref({ reading_level: 'B1', score: null })
const highlights = ref({ sentences: [], highlighted_words: [], hard_sentence_indices: [] })
const vocabItems = ref([])
const dueOnly = ref(false)
const localSavedWords = ref(new Set())

const showTestPopup = ref(false)
const testQuestions = ref([])
const testAnswers = ref({})

const showAnalysisPopup = ref(false)
const activeAnalysis = ref(null)
const activeSentenceText = ref('')
const activeSentenceIndex = ref(null)
const explainingIndex = ref(null)

// oMLX Studio state (Shadowing ASR, Bilingual TTS, Semantic Search, Vision OCR)
const recordingIndex = ref(null)
const scoringIndex = ref(null)
const shadowingResults = ref({})
let mediaRecorder = null
let recordedChunks = []

const bilingualLoading = ref(false)
const bilingualAudioUrl = ref('')

const semanticQuery = ref('')
const searchingSemantic = ref(false)
const semanticResults = ref([])

const visionLoading = ref(false)
const visionResult = ref(null)
const visionDialogueLoading = ref(false)
const visionDialogueUrl = ref('')

// Inline Kokoro audio playback + desktop keyboard navigation
const focusedSentenceIndex = ref(0)
const playingSentenceIndex = ref(null)
const playingVocabId = ref(null)
let inlineAudioPlayer = null

const hardSentenceSet = computed(() => new Set(highlights.value.hard_sentence_indices || []))

const savedWordSet = computed(() => {
  const set = new Set(localSavedWords.value)
  for (const item of vocabItems.value) {
    if (item?.word) set.add(String(item.word).toLowerCase())
  }
  return set
})

function isWordSaved(word) {
  if (!word) return false
  return savedWordSet.value.has(String(word).toLowerCase())
}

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
  const key = String(word).toLowerCase()
  localSavedWords.value = new Set([...localSavedWords.value, key])
  try {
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
  } catch {
    showToast('收藏失败，请重试')
  }
}

async function explainSentence(index, sentenceText) {
  if (explainingIndex.value !== null) return
  explainingIndex.value = index
  bilingualAudioUrl.value = ''
  try {
    const res = await analyzeSentence(articleId.value, {
      sentenceIndex: index,
      sentenceText,
      readingLevel: profile.value.reading_level
    })
    activeAnalysis.value = res?.data || res
    activeSentenceText.value = sentenceText
    activeSentenceIndex.value = index
    showAnalysisPopup.value = true
  } catch {
    showToast('句子精讲失败')
  } finally {
    explainingIndex.value = null
  }
}

async function toggleShadowing(index, referenceText) {
  if (recordingIndex.value === index && mediaRecorder) {
    mediaRecorder.stop()
    recordingIndex.value = null
    return
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    showToast('当前浏览器不支持麦克风录音')
    return
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    recordedChunks = []
    mediaRecorder = new MediaRecorder(stream)
    mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) recordedChunks.push(e.data)
    }
    mediaRecorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop())
      const blob = new Blob(recordedChunks, { type: 'audio/webm' })
      scoringIndex.value = index
      try {
        const res = await scoreShadowing(blob, referenceText)
        shadowingResults.value = { ...shadowingResults.value, [index]: res?.data || res }
      } catch (err) {
        showToast(err?.response?.data?.detail || '跟读评分失败，请重试')
      } finally {
        scoringIndex.value = null
      }
    }
    mediaRecorder.start()
    recordingIndex.value = index
  } catch {
    showToast('无法访问麦克风，请检查浏览器权限')
  }
}

async function playBilingualLesson() {
  if (!activeSentenceText.value || bilingualLoading.value) return
  bilingualLoading.value = true
  try {
    const blob = await fetchBilingualLessonAudio({
      sentence: activeSentenceText.value,
      translation_zh: activeAnalysis.value?.analysis?.translation_zh || '',
      grammar_structure: activeAnalysis.value?.analysis?.grammar_structure || '',
      voice: 'serena'
    })
    if (bilingualAudioUrl.value) URL.revokeObjectURL(bilingualAudioUrl.value)
    bilingualAudioUrl.value = URL.createObjectURL(blob instanceof Blob ? blob : new Blob([blob], { type: 'audio/mpeg' }))
  } catch (err) {
    showToast(err?.response?.data?.detail || '双语精讲语音生成失败')
  } finally {
    bilingualLoading.value = false
  }
}

async function runSemanticSearch() {
  const q = semanticQuery.value.trim()
  if (!q || searchingSemantic.value) return
  searchingSemantic.value = true
  try {
    const res = await semanticSearch(q, 10)
    const data = res?.data || res
    semanticResults.value = data?.results || []
    if (!semanticResults.value.length) showToast('未找到相关内容')
  } catch {
    showToast('语义搜索失败，请稍后重试')
  } finally {
    searchingSemantic.value = false
  }
}

async function handleVisionUpload(ev) {
  const file = ev.target?.files?.[0]
  if (!file) return
  visionLoading.value = true
  visionDialogueUrl.value = ''
  try {
    const res = await visionImportImage(file)
    visionResult.value = res?.data || res
    showToast('识图提取成功')
  } catch (err) {
    showToast(err?.response?.data?.detail || '识图提取失败，请重试')
  } finally {
    visionLoading.value = false
    if (ev.target) ev.target.value = ''
  }
}

async function playVisionDialogue() {
  if (!visionResult.value?.english_text || visionDialogueLoading.value) return
  visionDialogueLoading.value = true
  try {
    const res = await generateDialoguePodcast({
      title: visionResult.value.title,
      text: visionResult.value.english_text,
      reading_level: profile.value.reading_level || 'B2'
    })
    const data = res?.data || res
    visionDialogueUrl.value = data?.audio_url || ''
  } catch {
    showToast('双人播客生成失败')
  } finally {
    visionDialogueLoading.value = false
  }
}

function getOrCreateInlineAudio() {
  if (!inlineAudioPlayer) {
    inlineAudioPlayer = new Audio()
    inlineAudioPlayer.preload = 'auto'
  }
  return inlineAudioPlayer
}

async function playAudioBlob(blob) {
  activateAudioSource('inline')
  const audio = getOrCreateInlineAudio()
  audio.pause()
  const url = URL.createObjectURL(blob instanceof Blob ? blob : new Blob([blob], { type: 'audio/mpeg' }))
  audio.src = url
  audio.onended = () => URL.revokeObjectURL(url)
  await audio.play()
}

registerAudioSource('inline', () => {
  inlineAudioPlayer?.pause()
})

async function playInlineSentence(idx, sentenceText) {
  if (playingSentenceIndex.value === idx) return
  unlockAudioElement(getOrCreateInlineAudio())
  playingSentenceIndex.value = idx
  focusedSentenceIndex.value = idx
  try {
    const blob = await speakSentenceAudio(sentenceText, 'rose', 'en')
    await playAudioBlob(blob)
  } catch {
    showToast('原声播放失败')
  } finally {
    playingSentenceIndex.value = null
  }
}

async function playVocabAudio(item) {
  if (playingVocabId.value === item.id) return
  unlockAudioElement(getOrCreateInlineAudio())
  playingVocabId.value = item.id
  try {
    const text = item.context_sentence ? `${item.word}. ${item.context_sentence}` : item.word
    const blob = await speakSentenceAudio(text, 'rose', 'en')
    await playAudioBlob(blob)
  } catch {
    showToast('生词语音播放失败')
  } finally {
    playingVocabId.value = null
  }
}

function onStudyKeydown(e) {
  if (e.metaKey || e.ctrlKey || e.altKey || isTypingTarget(e.target)) return
  if (e.key === 'Escape') {
    showAnalysisPopup.value = false
    showTestPopup.value = false
    return
  }
  if (activeTab.value !== 'study') return
  const sentences = highlights.value.sentences || []
  if (!sentences.length) return

  if (e.key === 'j' || e.key === 'ArrowDown') {
    e.preventDefault()
    focusedSentenceIndex.value = Math.min(sentences.length - 1, focusedSentenceIndex.value + 1)
    document.getElementById(`study-sent-${focusedSentenceIndex.value}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  } else if (e.key === 'k' || e.key === 'ArrowUp') {
    e.preventDefault()
    focusedSentenceIndex.value = Math.max(0, focusedSentenceIndex.value - 1)
    document.getElementById(`study-sent-${focusedSentenceIndex.value}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  } else if (e.key === ' ') {
    e.preventDefault()
    const idx = focusedSentenceIndex.value
    playInlineSentence(idx, sentences[idx])
  } else if (e.key === 'e' || e.key === 'E') {
    e.preventDefault()
    const idx = focusedSentenceIndex.value
    explainSentence(idx, sentences[idx])
  } else if (e.key === 'r' || e.key === 'R') {
    e.preventDefault()
    const idx = focusedSentenceIndex.value
    toggleShadowing(idx, sentences[idx])
  }
}

async function submitReview(vocabId, quality) {
  await reviewVocab(vocabId, quality)
  recordStudyActivity('vocab', 1).catch(() => {})
  showToast('已更新复习计划')
  await loadVocab()
}

onMounted(async () => {
  window.addEventListener('keydown', onStudyKeydown)
  await Promise.all([loadProfileAndStudy(), loadVocab()])
})

onUnmounted(() => {
  window.removeEventListener('keydown', onStudyKeydown)
  inlineAudioPlayer?.pause()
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
  margin-bottom: 2px;
}

.level-row {
  display: flex;
  align-items: baseline;
  gap: 10px;
}

.level-badge {
  font-family: var(--readaria-serif);
  font-size: 30px;
  font-weight: 700;
  line-height: 1.15;
  color: var(--readaria-accent);
}

.level-sub {
  font-size: 12px;
  color: var(--readaria-muted);
  font-variant-numeric: tabular-nums;
}

.level-btn {
  min-height: 40px;
  padding: 0 16px;
  flex-shrink: 0;
}

.sub-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.sub-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--readaria-ink);
}

.sub-hint {
  font-size: 11px;
  color: var(--readaria-muted);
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
  border: 1px solid rgba(199, 91, 57, 0.28);
  background: rgba(199, 91, 57, 0.06);
  color: var(--readaria-ink);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  transition: transform 0.12s ease, background 0.15s ease, border-color 0.15s ease;
}

.word-chip.saved {
  background: rgba(27, 41, 58, 0.08);
  border-color: rgba(27, 41, 58, 0.24);
  color: var(--readaria-navy);
}

.word-chip:active {
  transform: scale(0.96);
}

.chip-mark {
  font-weight: 700;
  color: var(--readaria-accent);
}

.word-chip.saved .chip-mark {
  color: var(--readaria-navy);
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
  padding: 16px;
  border-radius: 18px;
  box-shadow: 0 4px 12px rgba(64, 45, 31, 0.03);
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
  margin: 8px 0 14px;
  font-family: var(--readaria-serif);
  font-size: 16px;
  line-height: 1.58;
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
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: transform 0.12s ease, background 0.15s ease;
}

.explain-btn:active:not(:disabled) {
  transform: scale(0.96);
  background: var(--readaria-stone);
}

.explain-btn:disabled {
  opacity: 0.72;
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
  padding: 2px 7px;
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
  max-height: 85dvh;
  display: flex;
  flex-direction: column;
  padding: 10px 16px 20px;
  background: var(--readaria-paper);
}

.sheet-handle {
  width: 36px;
  height: 4px;
  border-radius: 999px;
  background: rgba(23, 33, 48, 0.18);
  margin: 0 auto 10px;
  flex-shrink: 0;
}

.sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--readaria-border);
  margin-bottom: 12px;
  flex-shrink: 0;
}

.sheet-title-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sheet-header h3 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--readaria-ink);
}

.sheet-level-pill {
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--readaria-navy);
  color: var(--readaria-paper);
  font-size: 11px;
  font-weight: 700;
}

.sheet-close {
  width: 40px;
  height: 40px;
  border: none;
  border-radius: 50%;
  background: rgba(23, 33, 48, 0.05);
  color: var(--readaria-ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.sheet-close:active {
  background: rgba(23, 33, 48, 0.12);
}

.sheet-body {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  padding-bottom: 8px;
}

.analysis-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.orig-sentence-quote {
  margin: 0;
  padding: 12px 14px;
  border-left: 3px solid var(--readaria-accent);
  border-radius: 12px;
  background: var(--readaria-surface);
  font-family: var(--readaria-serif);
  font-size: 15px;
  line-height: 1.55;
  color: var(--readaria-ink);
}

.analysis-card {
  padding: 14px;
  border-radius: 16px;
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
}

.analysis-card--tint {
  background: rgba(199, 91, 57, 0.07);
  border-color: rgba(199, 91, 57, 0.18);
}

.analysis-kicker {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--readaria-accent);
  margin-bottom: 6px;
}

.analysis-translation {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
  line-height: 1.65;
  color: var(--readaria-ink);
}

.analysis-prose {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  color: var(--readaria-ink);
}

.clause-list {
  list-style: none;
  margin: 4px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.clause-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--readaria-paper);
}

.clause-num {
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--readaria-accent);
  background: var(--readaria-accent-soft);
  padding: 2px 6px;
  border-radius: 6px;
  flex-shrink: 0;
  margin-top: 2px;
}

.clause-text {
  font-size: 14px;
  line-height: 1.55;
  color: var(--readaria-ink);
}

.vocab-rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 4px;
}

.vocab-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 14px;
  background: var(--readaria-paper);
}

.vocab-row-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.vocab-row-top {
  display: flex;
  align-items: center;
  gap: 6px;
}

.vocab-row-word {
  font-family: var(--readaria-serif);
  font-size: 15px;
  color: var(--readaria-ink);
}

.vocab-row-meaning {
  font-size: 13px;
  color: var(--readaria-muted);
}

.vocab-save-btn {
  min-height: 36px;
  min-width: 72px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid rgba(199, 91, 57, 0.35);
  background: var(--readaria-surface);
  color: var(--readaria-accent);
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
  transition: transform 0.12s ease, background 0.15s ease;
}

.vocab-save-btn.saved {
  border-color: rgba(27, 41, 58, 0.2);
  background: rgba(27, 41, 58, 0.08);
  color: var(--readaria-navy);
}

.vocab-save-btn:active {
  transform: scale(0.95);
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

.sentence-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.shadow-btn.recording {
  border-color: #d64545;
  background: rgba(214, 69, 69, 0.1);
  color: #b83232;
}

.shadow-result {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--readaria-paper);
  border: 1px solid var(--readaria-border);
}

.shadow-score-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.shadow-score-badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--readaria-accent-soft);
  color: var(--readaria-accent);
  font-size: 12px;
  font-weight: 700;
}

.shadow-feedback {
  font-size: 12px;
  color: var(--readaria-muted);
}

.shadow-words {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.shadow-word {
  padding: 2px 7px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
}

.shadow-word.correct {
  background: rgba(16, 185, 129, 0.14);
  color: #065f46;
}

.shadow-word.missed,
.shadow-word.substituted {
  background: rgba(214, 69, 69, 0.14);
  color: #991b1b;
  text-decoration: underline wavy;
}

.bilingual-lesson-bar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.bilingual-audio {
  width: 100%;
  margin-top: 6px;
}

.studio-card {
  margin: 12px 14px;
}

.semantic-search-row {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}

.semantic-input {
  flex: 1;
  min-width: 0;
  height: 40px;
  padding: 0 12px;
  border-radius: 12px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 14px;
}

.semantic-results {
  margin-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.semantic-item {
  padding: 12px;
  border-radius: 12px;
  background: var(--readaria-paper);
  border: 1px solid var(--readaria-border);
}

.semantic-item-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--readaria-muted);
  margin-bottom: 4px;
}

.semantic-score {
  margin-left: auto;
  color: var(--readaria-accent);
  font-weight: 600;
}

.semantic-title {
  display: block;
  font-family: var(--readaria-serif);
  font-size: 15px;
  color: var(--readaria-ink);
  margin-bottom: 4px;
}

.semantic-summary {
  margin: 0;
  font-size: 13px;
  color: var(--readaria-muted);
  line-height: 1.5;
}

.vision-upload-label {
  margin-top: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 52px;
  padding: 12px 16px;
  border-radius: 14px;
  border: 1.5px dashed rgba(199, 91, 57, 0.45);
  background: rgba(199, 91, 57, 0.05);
  color: var(--readaria-accent);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.vision-file-input {
  display: none;
}

.vision-result {
  margin-top: 14px;
}

.vision-title {
  margin: 0 0 6px;
  font-family: var(--readaria-serif);
  font-size: 17px;
  color: var(--readaria-ink);
}

.vision-summary {
  margin: 0 0 10px;
  font-size: 13px;
  color: var(--readaria-muted);
}

.vision-sentences {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.vision-sent {
  margin: 0;
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--readaria-paper);
  font-size: 14px;
  line-height: 1.5;
}

.sentence-card.is-focused {
  border-color: var(--readaria-accent);
  box-shadow: 0 6px 20px rgba(199, 91, 57, 0.12);
}

.vocab-audio-btn {
  border: 1px solid var(--readaria-border);
  background: var(--readaria-paper);
  color: var(--readaria-accent);
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 12px;
  font-weight: 600;
}
</style>
