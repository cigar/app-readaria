<template>
  <div class="curated-daily-page" :class="{ 'is-desktop': isDesktop }">
    <!-- 移动端顶部导航栏：融入品牌暖纸色 -->
    <van-nav-bar
      v-if="!isDesktop"
      title="每日外刊精选"
      left-arrow
      fixed
      placeholder
      safe-area-inset-top
      class="editorial-nav"
      @click-left="$router.back()"
    >
      <template #right>
        <button
          type="button"
          class="nav-refresh-btn"
          :disabled="refreshing"
          aria-label="刷新今日精选"
          @click="handleRefresh"
        >
          <van-loading v-if="refreshing" size="16" color="var(--readaria-navy)" />
          <svg
            v-else
            viewBox="0 0 24 24"
            width="18"
            height="18"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <polyline points="23 4 23 10 17 10" />
            <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
          </svg>
        </button>
      </template>
    </van-nav-bar>

    <!-- 桌面端宽屏页头 -->
    <header v-else class="desktop-page-header">
      <div>
        <h1 class="desktop-page-title">每日外刊精选</h1>
        <p class="desktop-page-sub">5 大外刊主题 · 每日 Top 10 · 播客级自然朗读与分级精读</p>
      </div>
      <button
        type="button"
        class="desktop-refresh-btn"
        :disabled="refreshing"
        @click="handleRefresh"
      >
        <van-loading v-if="refreshing" size="14" color="var(--readaria-navy)" />
        <span>{{ refreshing ? '刷新中...' : '刷新今日精选' }}</span>
      </button>
    </header>

    <!-- 5 主题标签栏（主视觉统一暖陶色下划线） -->
    <div class="curated-shell">
      <!-- 🌅 每日 5 分钟全球外刊双人早报置顶卡 -->
      <section class="morning-hero">
        <div class="morning-hero-left">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;">
            <span class="morning-kicker" style="margin:0;">🌅 每日 5 分钟双人早报</span>
            <button
              type="button"
              class="dlg-ctrl-btn"
              style="height:24px;padding:0 9px;font-size:11px;"
              :disabled="morningLoading"
              @click="toggleMorningLang"
            >
              {{ morningLang === 'zh' ? '🇨🇳 中文版 · 切英文' : '🇺🇸 英文版 · 切中文' }}
            </button>
          </div>
          <h2 class="morning-title">
            {{ morningBriefing?.podcast_title || (morningLang === 'zh' ? 'Jack & Rose 中文 5 分钟速览今日热点' : 'Jack & Rose 带你 5 分钟速览今日全球头条') }}
          </h2>
          <p class="morning-sub">
            {{ morningBriefing ? '已预生成就绪 · 点击即刻免手连听，支持逐句高亮与暂停追问' : '串联中文精选 / 科技 / 财经 / 体育 / 生活 / 旅行核心头条' }}
          </p>
        </div>
        <button
          type="button"
          class="morning-play-btn"
          :disabled="morningLoading"
          @click="handlePlayMorningBriefing"
        >
          <van-loading v-if="morningLoading" size="15" color="#fbf7f0" />
          <span v-else>{{ morningBriefing ? '▶ 立即秒播' : '✨ 生成早报' }}</span>
        </button>
      </section>

      <van-tabs
        v-model:active="activeTopic"
        :sticky="!isDesktop"
        :offset-top="stickyOffsetTop"
        :swipeable="!isDesktop"
        color="var(--readaria-accent)"
        title-active-color="var(--readaria-ink)"
        title-inactive-color="var(--readaria-muted)"
        background="var(--readaria-paper)"
        class="editorial-tabs"
      >
      <van-tab
        v-for="topic in topics"
        :key="topic.id"
        :name="topic.id"
        :title="topic.name_zh"
      >
        <van-pull-refresh v-model="pullRefreshing" @refresh="handleRefresh">
          <!-- 单行紧凑播控条：发音人抽屉 + 播放模式 + 连播本主题 -->
          <div class="audio-strip">
            <div class="strip-left">
              <button type="button" class="chip-btn" @click="showVoiceSheet = true">
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
                  <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                  <line x1="12" y1="19" x2="12" y2="23" />
                </svg>
                <span>{{ activeVoiceName }}</span>
                <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.2">
                  <polyline points="6 9 12 15 18 9" />
                </svg>
              </button>

              <button type="button" class="chip-btn" @click="handleCyclePlayMode">
                <span>{{ playModeLabel }}</span>
              </button>

              <button type="button" class="chip-btn" @click="cycleSleepTimer">
                <span>{{ sleepLabel }}</span>
              </button>

              <button type="button" class="chip-btn" @click="cycleTheme">
                <span>{{ themeLabel }}</span>
              </button>
            </div>

            <button
              type="button"
              class="play-all-btn"
              :disabled="currentArticles.length === 0"
              @click="playAllInTopic"
            >
              <svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor">
                <path d="M8 5.14v14l11-7-11-7z" />
              </svg>
              <span>连播 ({{ currentArticles.length }})</span>
            </button>
          </div>

          <!-- 今日学习进度与 7 日打卡热力胶囊 -->
          <div class="study-capsule" @click="router.push({ name: 'learning-hub' })">
            <span class="capsule-pill">🔥 {{ studyStats.streak_days }} 天</span>
            <span class="capsule-pill subtle">CEFR {{ learningStats.level }}</span>
            <span class="capsule-text">
              待复习 <strong>{{ learningStats.dueVocab }}</strong> · 已掌握 <strong>{{ studyStats.mastered_vocab }}</strong>
            </span>
            <div v-if="studyStats.heatmap_7d?.length" class="mini-heatmap" aria-label="7日学习热力">
              <span
                v-for="day in studyStats.heatmap_7d"
                :key="day.date"
                class="heat-dot"
                :class="day.actions >= 4 ? 'lv3' : day.actions >= 2 ? 'lv2' : day.actions >= 1 ? 'lv1' : 'lv0'"
                :title="`${day.date}: ${day.actions} 次学习`"
              ></span>
            </div>
            <span class="capsule-go">精读 ›</span>
          </div>

          <!-- 骨架屏加载态（替代大片空白） -->
          <div v-if="loading" class="skeleton-list">
            <div v-for="i in 3" :key="i" class="skeleton-card">
              <div class="sk-row">
                <span class="sk-pill"></span>
                <span class="sk-meta"></span>
              </div>
              <div class="sk-title"></div>
              <div class="sk-title short"></div>
              <div class="sk-desc"></div>
              <div class="sk-actions">
                <span class="sk-btn"></span>
                <span class="sk-btn"></span>
              </div>
            </div>
          </div>

          <!-- 空态 -->
          <div v-else-if="currentArticles.length === 0" class="empty-wrap">
            <van-empty description="今日暂无精选文章">
              <van-button round size="small" type="primary" :loading="refreshing" @click="handleRefresh">
                刷新今日精选
              </van-button>
            </van-empty>
          </div>

          <!-- 文章卡片列表 -->
          <div v-else class="article-list">
            <article
              v-for="article in currentArticles"
              :key="article.id"
              class="article-card"
              :class="{ 'is-active': isArticleActive(article) }"
            >
              <div class="card-header">
                <span class="rank-badge">#{{ article.rank }}</span>
                <span class="source-name">{{ article.source || topic.name_en }}</span>
                <span v-if="article.reading_time" class="read-time">
                  {{ article.reading_time }} min
                </span>
              </div>

              <h3 class="article-title" @click="openStudy(article.id)">
                {{ article.title }}
              </h3>

              <p v-if="article.summary" class="article-summary">
                {{ article.summary }}
              </p>

              <div class="card-actions">
                <button
                  type="button"
                  class="action-primary"
                  :class="{ playing: isArticlePlaying(article) || isArticleLoading(article) }"
                  :disabled="isArticleLoading(article)"
                  @click="handlePlayArticle(article)"
                >
                  <van-loading v-if="isArticleLoading(article)" size="14" color="#fbf7f0" />
                  <svg v-else-if="isArticlePlaying(article)" viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
                    <rect x="6" y="5" width="4" height="14" rx="1" />
                    <rect x="14" y="5" width="4" height="14" rx="1" />
                  </svg>
                  <svg v-else viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
                    <path d="M8 5.14v14l11-7-11-7z" />
                  </svg>
                  <span>
                    {{ isArticleLoading(article) ? '准备音频...' : isArticlePlaying(article) ? '暂停朗读' : `${activeVoiceName} 朗读` }}
                  </span>
                </button>

                <button
                  type="button"
                  class="action-secondary"
                  @click="openStudy(article.id)"
                >
                  分级精读 / 生词
                </button>

                <button
                  type="button"
                  class="action-secondary dialogue-btn"
                  :disabled="dialogueLoadingId === article.id"
                  @click="handleOpenDialogue(article)"
                >
                  <van-loading v-if="dialogueLoadingId === article.id" size="13" color="var(--readaria-accent)" />
                  <span v-else>🎙️ 双人播客</span>
                </button>
              </div>
            </article>
          </div>
        </van-pull-refresh>
      </van-tab>
    </van-tabs>
    </div>

    <!-- 发音人选择（手机底部抽屉 / 平板与桌面居中弹窗） -->
    <van-popup
      v-model:show="showVoiceSheet"
      :position="isMobile ? 'bottom' : 'center'"
      round
      safe-area-inset-bottom
      :class="isMobile ? '' : 'responsive-center-popup'"
    >
      <div class="voice-sheet">
        <div v-if="isMobile" class="sheet-handle"></div>
        <div class="sheet-header">
          <h3>选择朗读发音人</h3>
          <van-icon name="cross" size="18" @click="showVoiceSheet = false" />
        </div>
        <div class="voice-grid">
          <button
            v-for="voice in voices"
            :key="voice.id"
            type="button"
            class="voice-option"
            :class="{ active: playerStore.selectedVoiceId === voice.id }"
            @click="selectVoice(voice.id)"
          >
            <span class="voice-name">{{ voice.name }}</span>
            <van-icon
              v-if="playerStore.selectedVoiceId === voice.id"
              name="success"
              size="16"
              color="var(--readaria-accent)"
            />
          </button>
        </div>
      </div>
    </van-popup>

    <!-- NotebookLM 风格双人播客弹窗（收起后自动后台继续播放） -->
    <van-popup
      v-model:show="dialogueStore.isSheetOpen"
      :position="isMobile ? 'bottom' : 'center'"
      round
      safe-area-inset-bottom
      :class="isMobile ? '' : 'responsive-center-popup'"
    >
      <div class="dialogue-sheet">
        <div v-if="isMobile" class="sheet-handle"></div>
        <div class="sheet-header">
          <h3>🎙️ {{ dialogueStore.activeDialogue?.podcast_title || 'NotebookLM 双人播客' }}</h3>
          <div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
            <button
              v-if="lastDialogueArticle"
              type="button"
              class="dlg-ctrl-btn"
              :disabled="dialogueStore.isPreparingScript"
              @click="toggleDialogueLang"
            >
              {{ (dialogueStore.activeDialogue?.lang || 'en') === 'zh' ? '切英文' : '切中文' }}
            </button>
            <van-icon name="cross" size="18" @click="dialogueStore.isSheetOpen = false" />
          </div>
        </div>
        <div v-if="dialogueStore.isPreparingScript" class="dialogue-loading-state">
          <van-loading size="28" color="var(--readaria-accent)" />
          <p>Jack &amp; Rose 正在为你准备双人播客对话...</p>
        </div>
        <div v-else-if="dialogueStore.activeDialogue" class="dialogue-body">
          <!-- 原生级播控栏（上一轮 / -5s / 播放暂停 / 下一轮 / 倍速 / 后台播） -->
          <div class="dialogue-controls-bar">
            <button type="button" class="dlg-ctrl-btn" aria-label="上一句" @click="dialogueStore.stepTurn(-1)">⏮</button>
            <button type="button" class="dlg-ctrl-btn" @click="dialogueStore.seekRelative(-5)">-5s</button>
            <button
              type="button"
              class="dlg-ctrl-play"
              :disabled="dialogueStore.isLoading"
              @click="dialogueStore.togglePlayPause()"
            >
              <van-loading v-if="dialogueStore.isLoading" size="16" color="#fbf7f0" />
              <span v-else>{{ dialogueStore.isPlaying ? '暂停' : '播放' }}</span>
            </button>
            <button type="button" class="dlg-ctrl-btn" aria-label="下一句" @click="dialogueStore.stepTurn(1)">⏭</button>
            <button type="button" class="dlg-ctrl-btn" @click="dialogueStore.cycleSpeed()">
              {{ dialogueStore.playbackRate }}x
            </button>
            <button
              v-if="dialogueStore.activeDialogue?.audio_url"
              type="button"
              class="dlg-ctrl-btn"
              :disabled="dialogueStore.isCachingOffline"
              @click="handleToggleOfflineDialogue"
            >
              {{ dialogueStore.isCachingOffline ? '缓存中' : (dialogueStore.offlineCachedFlag ? '✓ 已离线' : '离线') }}
            </button>
            <button type="button" class="dlg-ctrl-btn" @click="dialogueStore.isSheetOpen = false">
              后台
            </button>
          </div>
          <div class="dlg-slider-wrap">
            <van-slider
              :model-value="dialogueStore.progress"
              :min="0"
              :max="100"
              bar-height="4px"
              button-size="14px"
              active-color="#c75b39"
              inactive-color="rgba(23, 33, 48, 0.14)"
              @change="(val) => dialogueStore.seekToPercent(val)"
            />
          </div>
          <p class="dialogue-hint">
            {{ dialogueStore.isTurnStreaming ? '⚡ 2 秒流式边合成边播 · 点任意对话可立即跳播' : '点任意对话可立即跳播 · 收起弹窗可后台边听边逛' }}
          </p>
          <div class="dialogue-turns">
            <div
              v-for="turn in dialogueStore.activeDialogue.turns"
              :key="turn.index"
              :id="`dlg-turn-${turn.index}`"
              class="dialogue-turn"
              :class="[turn.speaker, { 'is-speaking': dialogueStore.activeTurnIndex === turn.index }]"
              @click="dialogueStore.seekToTurn(turn)"
            >
              <div class="turn-head">
                <span class="turn-speaker">{{ turn.speaker === 'jack' ? 'Jack' : 'Rose' }}</span>
                <span v-if="dialogueStore.activeTurnIndex === turn.index" class="turn-live">正在朗读</span>
              </div>
              <p class="turn-en">{{ turn.text }}</p>
              <p v-if="turn.translation_zh" class="turn-zh">{{ turn.translation_zh }}</p>
            </div>
          </div>

          <!-- 暂停向主播提问 -->
          <div class="dialogue-qa-box">
            <div class="dialogue-qa-row">
              <input
                v-model="dialogueQuestion"
                type="text"
                class="dialogue-qa-input"
                placeholder="听不懂随时问主播（如：这句话里的短语什么意思？）"
                @focus="pauseDialogueForQuestion"
                @keyup.enter="submitDialogueQuestion"
              />
              <button
                type="button"
                class="dialogue-qa-btn"
                :disabled="askingDialogue || !dialogueQuestion.trim()"
                @click="submitDialogueQuestion"
              >
                {{ askingDialogue ? '思考中...' : '问主播' }}
              </button>
            </div>
            <div v-if="dialogueAnswer" class="dialogue-qa-answer">
              <p class="qa-text"><strong>Rose：</strong>{{ dialogueAnswer.answer_zh }}</p>
              <p v-if="dialogueAnswer.key_takeaway" class="qa-tip">💡 {{ dialogueAnswer.key_takeaway }}</p>
            </div>
          </div>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import {
  getAvailableVoices,
  getDailyCuratedArticles,
  getLearningProfile,
  listVocab,
  prepareArticleTTS,
  refreshDailyCurated,
  setServerPlaybackMode
} from '@/api/learning'
import {
  askDialogueHost,
  generateDialogueScript,
  generateMorningBriefing,
  getMorningBriefing,
  getStudyStats,
  recordStudyActivity
} from '@/api/omlx'
import { usePlayerStore } from '@/stores/playerStore'
import { useDialoguePlayerStore } from '@/stores/dialoguePlayerStore'
import { activateAudioSource, registerAudioSource } from '@/composables/useAudioCoordinator'
import { useBreakpoint } from '@/composables/useBreakpoint'
import { useThemeMode } from '@/composables/useThemeMode'
import { useSleepTimer } from '@/composables/useSleepTimer'

const router = useRouter()
const playerStore = usePlayerStore()
const dialogueStore = useDialoguePlayerStore()
registerAudioSource('article', () => {
  if (playerStore.isPlaying) playerStore.togglePlayPause()
})
const { isMobile, isDesktop } = useBreakpoint()
const { themeLabel, cycleTheme } = useThemeMode()
const { sleepLabel, cycleSleepTimer } = useSleepTimer(playerStore)
const stickyOffsetTop = computed(() => {
  const nav = typeof document !== 'undefined' ? document.querySelector('.curated-daily-page .van-nav-bar') : null
  return nav ? Math.round(nav.getBoundingClientRect().height) : 46
})

const loading = ref(false)
const refreshing = ref(false)
const pullRefreshing = ref(false)
const showVoiceSheet = ref(false)
const showDialogueSheet = ref(false)
const dialogueLoadingId = ref(null)
const activeDialogue = ref(null)
const dialogueAudioRef = ref(null)
const activeTurnIndex = ref(0)
const dialogueQuestion = ref('')
const askingDialogue = ref(false)
const dialogueAnswer = ref(null)
const learningStats = ref({ level: 'B1', dueVocab: 0 })
const studyStats = ref({ streak_days: 0, mastered_vocab: 0, today_actions: 0, heatmap_7d: [] })
const morningBriefing = ref(null)
const morningLoading = ref(false)
const streamingTurnUrl = ref('')
const turnAudioCache = new Map()
const isTurnStreaming = computed(() => Boolean(activeDialogue.value && !activeDialogue.value.audio_url))
const currentDialogueAudioSrc = computed(() => activeDialogue.value?.audio_url || streamingTurnUrl.value || '')
const activeTopic = ref('tech')
const topics = ref([
  { id: 'china', name_zh: '中文精选', name_en: 'Chinese' },
  { id: 'tech', name_zh: '科技', name_en: 'Technology' },
  { id: 'finance', name_zh: '财经', name_en: 'Finance' },
  { id: 'sports', name_zh: '体育', name_en: 'Sports' },
  { id: 'lifestyle', name_zh: '生活', name_en: 'Lifestyle' },
  { id: 'travel', name_zh: '旅行', name_en: 'Travel' }
])
const articlesByTopic = ref({})
const voices = ref([
  { id: 'jack', name: 'Jack' },
  { id: 'rose', name: 'Rose' },
  { id: 'oliver', name: 'Oliver' },
  { id: 'emma', name: 'Emma' }
])

const currentArticles = computed(() => articlesByTopic.value[activeTopic.value] || [])

const activeVoiceName = computed(() => {
  const found = voices.value.find((v) => v.id === playerStore.selectedVoiceId)
  return found?.name || (playerStore.selectedVoiceId || 'Jack')
})

const playModeLabel = computed(() => {
  if (playerStore.playMode === 'single_once') return '只播一篇'
  if (playerStore.playMode === 'single_loop') return '单篇循环'
  return '列表连播'
})

function isArticleActive(article) {
  const cur = playerStore.currentArticle
  if (!cur) return false
  return (cur.id && cur.id === article.id) || (cur.url && cur.url === article.url)
}

function isArticlePlaying(article) {
  return isArticleActive(article) && playerStore.isPlaying && !playerStore.isPaused
}

async function loadData() {
  loading.value = true
  try {
    const [curatedRes, voicesRes] = await Promise.all([
      getDailyCuratedArticles(),
      getAvailableVoices().catch(() => null)
    ])
    const data = curatedRes?.data || curatedRes
    if (data?.topics?.length) topics.value = data.topics
    articlesByTopic.value = data?.articles_by_topic || {}
    const vData = voicesRes?.data || voicesRes
    if (vData?.voices?.length) voices.value = vData.voices
  } catch {
    showToast('加载每日精选失败')
  } finally {
    loading.value = false
  }
}

async function handleRefresh() {
  refreshing.value = true
  try {
    const res = await refreshDailyCurated()
    const data = res?.data || res
    await loadData()
    if (data?.async) {
      showToast('已启动后台刷新，最新精选将自动同步')
      setTimeout(() => { loadData().catch(() => {}) }, 4500)
      setTimeout(() => { loadData().catch(() => {}) }, 11000)
    } else {
      showToast('已更新今日全部主题精选')
    }
  } catch {
    showToast('刷新失败，请检查后端网络')
  } finally {
    refreshing.value = false
    pullRefreshing.value = false
  }
}

function selectVoice(voiceId) {
  playerStore.setSelectedVoice(voiceId)
  showVoiceSheet.value = false
  showToast(`已切换发音人：${activeVoiceName.value}`)
}

async function handleCyclePlayMode() {
  const next = playerStore.cyclePlayMode()
  try {
    await setServerPlaybackMode(next)
  } catch {
    // non-blocking
  }
  showToast(`播放模式：${playModeLabel.value}`)
}

const loadingArticleId = ref(null)

function isArticleLoading(article) {
  if (loadingArticleId.value === article.id) return true
  return isArticleActive(article) && playerStore.isLoadingAudio
}

async function handlePlayArticle(article) {
  if (isArticleActive(article)) {
    playerStore.togglePlayPause()
    return
  }
  // 同步响应：不阻塞等待 prepareArticleTTS，直接保持 iOS Safari 用户手势上下文立即启动流式播放
  activateAudioSource('article')
  loadingArticleId.value = article.id
  try {
    await playerStore.playArticle(article)
    recordStudyActivity('listen', 1).catch(() => {})
  } finally {
    if (loadingArticleId.value === article.id) {
      loadingArticleId.value = null
    }
  }
}

async function playAllInTopic() {
  if (!currentArticles.value.length) return
  activateAudioSource('article')
  playerStore.setPlayMode('sequential')
  loadingArticleId.value = currentArticles.value[0]?.id || null
  try {
    await playerStore.playFromList(currentArticles.value, 0)
    recordStudyActivity('listen', 1).catch(() => {})
  } finally {
    loadingArticleId.value = null
  }
}

function openStudy(articleId) {
  router.push({ name: 'learning-hub', query: { articleId } })
}

watch(
  () => dialogueStore.activeTurnIndex,
  (idx) => {
    if (dialogueStore.isSheetOpen) {
      document.getElementById(`dlg-turn-${idx}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
  }
)

const lastDialogueArticle = ref(null)

async function handleOpenDialogue(article, explicitLang = null) {
  // 1. 同步在点击手势内解锁 iOS Safari 音频上下文，防止异步返回后被拦截
  dialogueStore.primeAudioGesture()
  activateAudioSource('dialogue')
  lastDialogueArticle.value = article
  dialogueLoadingId.value = article.id
  dialogueAnswer.value = null
  dialogueQuestion.value = ''
  // 2. 0ms 乐观展开弹窗，像原生 App 一样即时响应
  dialogueStore.isPreparingScript = true
  dialogueStore.isSheetOpen = true
  try {
    const res = await generateDialogueScript({
      article_id: article.id,
      title: article.title,
      reading_level: learningStats.value.level || 'B2',
      ...(explicitLang ? { lang: explicitLang } : {})
    })
    const dialogue = res?.data || res
    dialogueStore.isPreparingScript = false
    recordStudyActivity('listen', 1).catch(() => {})
    await dialogueStore.startDialogue(dialogue, true)
  } catch (err) {
    dialogueStore.isPreparingScript = false
    dialogueStore.isSheetOpen = false
    showToast(err?.response?.data?.detail || '双人播客生成失败，请稍后重试')
  } finally {
    dialogueLoadingId.value = null
  }
}

function toggleDialogueLang() {
  if (!lastDialogueArticle.value || dialogueStore.isPreparingScript) return
  const current = dialogueStore.activeDialogue?.lang || 'en'
  const next = current === 'zh' ? 'en' : 'zh'
  handleOpenDialogue(lastDialogueArticle.value, next)
}

const morningLang = ref(localStorage.getItem('readaria_morning_lang') || 'zh')

async function toggleMorningLang() {
  morningLang.value = morningLang.value === 'zh' ? 'en' : 'zh'
  localStorage.setItem('readaria_morning_lang', morningLang.value)
  morningBriefing.value = null
  try {
    const mRes = await getMorningBriefing(null, morningLang.value)
    const m = mRes?.data || mRes
    if (m?.ready && m?.briefing) morningBriefing.value = m.briefing
  } catch {}
}

async function handlePlayMorningBriefing() {
  dialogueStore.primeAudioGesture()
  activateAudioSource('dialogue')
  if (morningBriefing.value) {
    dialogueAnswer.value = null
    dialogueQuestion.value = ''
    recordStudyActivity('listen', 1).catch(() => {})
    await dialogueStore.startDialogue(morningBriefing.value, true)
    return
  }
  morningLoading.value = true
  dialogueStore.isPreparingScript = true
  dialogueStore.isSheetOpen = true
  try {
    const res = await generateMorningBriefing(null, morningLang.value)
    const data = res?.data || res
    dialogueStore.isPreparingScript = false
    if (data?.briefing) {
      morningBriefing.value = data.briefing
      recordStudyActivity('listen', 1).catch(() => {})
      await dialogueStore.startDialogue(data.briefing, true)
    }
  } catch (err) {
    dialogueStore.isPreparingScript = false
    dialogueStore.isSheetOpen = false
    showToast(err?.response?.data?.detail || '每日早报生成失败，请稍后重试')
  } finally {
    morningLoading.value = false
  }
}

function pauseDialogueForQuestion() {
  dialogueStore.pause()
}

async function handleToggleOfflineDialogue() {
  try {
    const cached = await dialogueStore.toggleOfflineCache()
    showToast(cached ? '已缓存到本地，断网/地铁也能秒播' : '已移除本地离线缓存')
  } catch {
    showToast('离线缓存失败，请稍后重试')
  }
}

async function submitDialogueQuestion() {
  const q = dialogueQuestion.value.trim()
  if (!q || askingDialogue.value || !dialogueStore.activeDialogue) return
  askingDialogue.value = true
  try {
    const res = await askDialogueHost({
      question: q,
      podcast_title: dialogueStore.activeDialogue.podcast_title || 'BlinkCast Dialogue',
      turns: dialogueStore.activeDialogue.turns || [],
      reading_level: learningStats.value.level || 'B2'
    })
    dialogueAnswer.value = res?.data || res
  } catch (err) {
    showToast(err?.response?.data?.detail || '主播答疑暂不可用')
  } finally {
    askingDialogue.value = false
  }
}

async function loadStudyStats() {
  try {
    const [pRes, vRes, sRes, mRes] = await Promise.all([
      getLearningProfile().catch(() => null),
      listVocab(true).catch(() => null),
      getStudyStats().catch(() => null),
      getMorningBriefing(null, morningLang.value).catch(() => null)
    ])
    const p = pRes?.data || pRes
    const v = vRes?.data || vRes
    const s = sRes?.data || sRes
    const m = mRes?.data || mRes
    learningStats.value = {
      level: p?.reading_level || 'B1',
      dueVocab: Array.isArray(v?.items) ? v.items.length : 0
    }
    if (s) studyStats.value = s
    if (m?.ready && m?.briefing) morningBriefing.value = m.briefing
  } catch {
    // non-blocking
  }
}

onMounted(() => {
  loadData()
  loadStudyStats()
})
</script>

<style scoped>
.curated-daily-page {
  min-height: 100dvh;
  background: var(--readaria-paper);
  padding-bottom: calc(96px + env(safe-area-inset-bottom, 0px));
}

.editorial-nav :deep(.van-nav-bar) {
  background: var(--readaria-paper);
}

.editorial-nav :deep(.van-nav-bar::after) {
  border-bottom-color: var(--readaria-border);
}

.editorial-nav :deep(.van-nav-bar__title) {
  font-weight: 600;
  color: var(--readaria-ink);
}

.nav-refresh-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--readaria-navy);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.nav-refresh-btn:active {
  background: rgba(27, 41, 58, 0.08);
}

.editorial-tabs :deep(.van-tabs__wrap) {
  border-bottom: 1px solid var(--readaria-border);
}

.editorial-tabs :deep(.van-tab) {
  font-size: 14px;
  font-weight: 500;
}

.editorial-tabs :deep(.van-tab--active) {
  font-weight: 600;
}

/* 紧凑单行播控条 */
.audio-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 14px 4px;
}

.strip-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.chip-btn {
  height: 34px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-surface);
  color: var(--readaria-ink);
  font-size: 12px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  transition: background 0.15s ease;
}

.chip-btn:active {
  background: var(--readaria-stone);
}

.play-all-btn {
  height: 34px;
  padding: 0 14px;
  border-radius: 999px;
  border: none;
  background: var(--readaria-cta-bg);
  color: var(--readaria-cta-fg);
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  flex-shrink: 0;
  transition: opacity 0.15s ease, transform 0.12s ease;
}

.play-all-btn:active:not(:disabled) {
  transform: scale(0.96);
}

.play-all-btn:disabled {
  opacity: 0.4;
}

/* 骨架屏 */
.skeleton-list {
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.skeleton-card {
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
  border-radius: 18px;
  padding: 16px;
}

.sk-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.sk-pill,
.sk-meta,
.sk-title,
.sk-desc,
.sk-btn {
  display: block;
  border-radius: 6px;
  background: linear-gradient(90deg, rgba(27, 41, 58, 0.06) 25%, rgba(27, 41, 58, 0.11) 50%, rgba(27, 41, 58, 0.06) 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s infinite linear;
}

.sk-pill { width: 32px; height: 18px; }
.sk-meta { width: 92px; height: 14px; }
.sk-title { width: 100%; height: 18px; margin-bottom: 8px; }
.sk-title.short { width: 68%; margin-bottom: 12px; }
.sk-desc { width: 92%; height: 13px; margin-bottom: 14px; }
.sk-actions { display: flex; gap: 8px; }
.sk-btn { width: 104px; height: 34px; border-radius: 999px; }

.empty-wrap {
  padding: 36px 16px;
}

/* 文章卡片 */
.article-list {
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.article-card {
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
  border-radius: 18px;
  padding: 16px;
  box-shadow: 0 4px 14px rgba(64, 45, 31, 0.04);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.article-card.is-active {
  border-color: rgba(199, 91, 57, 0.45);
  box-shadow: 0 8px 22px rgba(199, 91, 57, 0.1);
}

.card-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--readaria-muted);
  margin-bottom: 8px;
}

.rank-badge {
  background: var(--readaria-accent-soft);
  color: var(--readaria-accent);
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  font-variant-numeric: tabular-nums;
}

.source-name {
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.read-time {
  margin-left: auto;
  flex-shrink: 0;
  font-variant-numeric: tabular-nums;
}

.article-title {
  margin: 0 0 8px;
  font-family: var(--readaria-serif);
  font-size: 18px;
  font-weight: 700;
  line-height: 1.32;
  color: var(--readaria-ink);
}

.article-summary {
  margin: 0 0 14px;
  font-size: 13px;
  line-height: 1.55;
  color: var(--readaria-muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.card-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.action-primary,
.action-secondary {
  height: 38px;
  padding: 0 14px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  transition: transform 0.12s ease, background 0.15s ease;
}

.action-primary {
  border: none;
  background: var(--readaria-cta-bg);
  color: var(--readaria-cta-fg);
}

.action-primary.playing {
  background: var(--readaria-accent);
}

.action-secondary {
  border: 1px solid var(--readaria-border);
  background: transparent;
  color: var(--readaria-navy);
}

.action-primary:active,
.action-secondary:active {
  transform: scale(0.96);
}

/* 发音人底部抽屉 */
.voice-sheet {
  padding: 10px 20px 24px;
  background: var(--readaria-surface);
}

.sheet-handle {
  width: 36px;
  height: 4px;
  border-radius: 999px;
  background: rgba(23, 33, 48, 0.16);
  margin: 0 auto 12px;
}

.sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.sheet-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--readaria-ink);
}

.voice-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}

.voice-option {
  height: 48px;
  padding: 0 16px;
  border-radius: 14px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 15px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.voice-option.active {
  border-color: var(--readaria-accent);
  background: rgba(199, 91, 57, 0.08);
  color: var(--readaria-ink);
}

@keyframes shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

.desktop-page-header {
  max-width: 1180px;
  margin: 0 auto;
  padding: 28px 24px 12px;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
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

.desktop-refresh-btn {
  height: 38px;
  padding: 0 16px;
  border-radius: 999px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-surface);
  color: var(--readaria-navy);
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.curated-shell {
  width: 100%;
  margin: 0 auto;
}

.article-card {
  display: flex;
  flex-direction: column;
}

.card-actions {
  margin-top: auto;
  flex-wrap: wrap;
}

/* 平板端（640px - 1023px）：居中双列卡片 */
@media (min-width: 640px) {
  .curated-shell {
    max-width: 880px;
    padding: 0 16px;
  }

  .article-list,
  .skeleton-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    padding: 14px 14px 28px;
  }

  .voice-sheet {
    min-width: 400px;
    padding: 22px 24px 24px;
  }
}

/* 桌面端（>= 1024px）：宽屏编辑级多列布局 */
@media (min-width: 1024px) {
  .curated-daily-page {
    padding-bottom: 96px;
  }

  .curated-shell {
    max-width: 1180px;
    padding: 0 24px;
  }

  .article-list,
  .skeleton-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
    padding: 18px 0 28px;
  }

  .article-card:hover {
    border-color: rgba(199, 91, 57, 0.35);
    box-shadow: 0 10px 26px rgba(64, 45, 31, 0.08);
    transform: translateY(-1px);
  }
}

.dialogue-btn {
  border-color: rgba(199, 91, 57, 0.35);
  color: var(--readaria-accent);
}

.dialogue-sheet {
  max-height: 82dvh;
  display: flex;
  flex-direction: column;
  padding: 14px 20px 22px;
  background: var(--readaria-surface);
}

.dialogue-body {
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.dialogue-audio {
  width: 100%;
  border-radius: 12px;
}

.dialogue-controls-bar {
  display: flex;
  align-items: center;
  gap: 8px;
}

.dlg-ctrl-play {
  flex: 1;
  height: 40px;
  border: none;
  border-radius: 999px;
  background: var(--readaria-accent);
  color: #fbf7f0;
  font-size: 14px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.dlg-ctrl-btn {
  height: 38px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-paper);
  color: var(--readaria-ink);
  font-size: 12px;
  font-weight: 600;
}

.dlg-progress-track {
  width: 100%;
  height: 4px;
  border-radius: 999px;
  background: var(--readaria-border);
  overflow: hidden;
}

.dlg-progress-fill {
  height: 100%;
  background: var(--readaria-accent);
  transition: width 0.2s linear;
}

.dlg-slider-wrap {
  padding: 6px 4px;
}

.dialogue-loading-state {
  padding: 36px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: var(--readaria-muted);
  font-size: 14px;
}

.dialogue-turns {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.dialogue-turn {
  padding: 12px 14px;
  border-radius: 14px;
  background: var(--readaria-elevated);
  border: 1px solid var(--readaria-border);
  cursor: pointer;
  transition: border-color 0.2s ease, background 0.2s ease, transform 0.12s ease;
}

.dialogue-turn.is-speaking {
  border-color: var(--readaria-accent);
  background: rgba(199, 91, 57, 0.08);
  box-shadow: 0 6px 18px rgba(199, 91, 57, 0.12);
}

.turn-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.turn-live {
  font-size: 11px;
  font-weight: 600;
  color: var(--readaria-accent);
}

.dialogue-hint {
  margin: 0;
  font-size: 12px;
  color: var(--readaria-muted);
}

.dialogue-qa-box {
  margin-top: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--readaria-border);
}

.dialogue-qa-row {
  display: flex;
  gap: 8px;
}

.dialogue-qa-input {
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 12px;
  border-radius: 12px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-paper);
  color: var(--readaria-ink);
  font-size: 13px;
}

.dialogue-qa-btn {
  height: 38px;
  padding: 0 14px;
  border: none;
  border-radius: 12px;
  background: var(--readaria-accent);
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  flex-shrink: 0;
}

.dialogue-qa-btn:disabled {
  opacity: 0.45;
}

.dialogue-qa-answer {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--readaria-accent-soft);
  font-size: 13px;
  line-height: 1.55;
  color: var(--readaria-ink);
}

.qa-text {
  margin: 0 0 4px;
}

.qa-tip {
  margin: 0;
  font-size: 12px;
  color: var(--readaria-muted);
}

.study-capsule {
  margin: 0 14px 4px;
  padding: 10px 14px;
  border-radius: 14px;
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: var(--readaria-muted);
  cursor: pointer;
}

.capsule-pill {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--readaria-accent-soft);
  color: var(--readaria-accent);
  font-size: 11px;
  font-weight: 700;
  flex-shrink: 0;
}

.capsule-text {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.capsule-text strong {
  color: var(--readaria-ink);
}

.capsule-go {
  color: var(--readaria-accent);
  font-weight: 600;
  flex-shrink: 0;
}

.capsule-pill.subtle {
  background: rgba(23, 33, 48, 0.08);
  color: var(--readaria-ink);
}

.mini-heatmap {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.heat-dot {
  width: 8px;
  height: 8px;
  border-radius: 3px;
  background: rgba(23, 33, 48, 0.1);
}

.heat-dot.lv1 { background: rgba(199, 91, 57, 0.35); }
.heat-dot.lv2 { background: rgba(199, 91, 57, 0.68); }
.heat-dot.lv3 { background: var(--readaria-accent); }

.morning-hero {
  margin: 12px 14px 8px;
  padding: 16px 18px;
  border-radius: 20px;
  background: linear-gradient(135deg, #172130 0%, #24344c 60%, #3a2d28 100%);
  color: #fbf7f0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  box-shadow: 0 12px 28px rgba(23, 33, 48, 0.16);
}

.morning-hero-left {
  min-width: 0;
  flex: 1;
}

.morning-kicker {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.03em;
  color: #f3a483;
  margin-bottom: 4px;
}

.morning-title {
  margin: 0 0 4px;
  font-family: var(--readaria-serif);
  font-size: 17px;
  font-weight: 700;
  line-height: 1.35;
  color: #fbf7f0;
}

.morning-sub {
  margin: 0;
  font-size: 12px;
  color: rgba(251, 247, 240, 0.74);
  line-height: 1.45;
}

.morning-play-btn {
  height: 40px;
  padding: 0 16px;
  border: none;
  border-radius: 999px;
  background: #c75b39;
  color: #fbf7f0;
  font-size: 13px;
  font-weight: 700;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  box-shadow: 0 6px 16px rgba(199, 91, 57, 0.35);
}

.morning-play-btn:disabled {
  opacity: 0.6;
}

@media (max-width: 520px) {
  .morning-hero {
    flex-direction: column;
    align-items: stretch;
  }
  .morning-play-btn {
    width: 100%;
  }
}

.dialogue-turn.rose {
  border-left: 3px solid var(--readaria-accent);
}

.dialogue-turn.jack {
  border-left: 3px solid var(--readaria-navy);
}

.turn-speaker {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--readaria-accent);
  margin-bottom: 4px;
}

.turn-en {
  margin: 0 0 4px;
  font-family: var(--readaria-serif);
  font-size: 15px;
  line-height: 1.5;
  color: var(--readaria-ink);
}

.turn-zh {
  margin: 0;
  font-size: 13px;
  color: var(--readaria-muted);
  line-height: 1.5;
}

@media (min-width: 640px) {
  .dialogue-sheet {
    width: min(620px, 90vw);
    padding: 22px 24px 24px;
  }
}

@media (min-width: 1360px) {
  .article-list,
  .skeleton-list {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>
