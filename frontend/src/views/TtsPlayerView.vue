<template>
  <div class="tts-player-page">
    <!-- 顶部透明导航栏（融入纸张底色 + 安全区） -->
    <header class="player-topbar">
      <button
        type="button"
        class="topbar-btn"
        :aria-label="$t('common.back') || 'Back'"
        @click="goBack"
      >
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>

      <div class="topbar-meta">
        <span class="topbar-label">{{ $t('player.nowPlaying') }}</span>
        <span class="topbar-source">{{ getSourceName(currentArticle?.source) }}</span>
      </div>

      <button
        type="button"
        class="topbar-btn"
        :disabled="!canOpenArticle"
        :aria-label="$t('player.openArticle')"
        @click="openArticle"
      >
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
          <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
          <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
        </svg>
      </button>
    </header>

    <!-- 主体内容区：支持「封面声波 / 同步字幕」一键切换（统一 AppSegmented） -->
    <main class="player-body">
      <div class="view-mode-wrap">
        <AppSegmented
          :model-value="showTranscriptView ? 'transcript' : 'cover'"
          :options="[
            { value: 'cover', label: '封面' },
            { value: 'transcript', label: `同步字幕 (${transcriptSentences.length})` }
          ]"
          aria-label="播放视图切换"
          @change="(v) => (showTranscriptView = v === 'transcript')"
        />
      </div>

      <!-- 同步字幕视图（类 Apple Music 歌词页：实时高亮 + 点击跳播） -->
      <div v-if="showTranscriptView" class="transcript-panel">
        <p v-if="transcriptSentences.length === 0" class="transcript-empty">暂无可显示的同步字幕</p>
        <div
          v-for="(sent, idx) in transcriptSentences"
          :key="idx"
          :id="`player-sent-${idx}`"
          class="transcript-line"
          :class="{ active: idx === activeTranscriptIndex }"
          @click="seekToSentence(idx)"
        >
          <span class="transcript-idx">{{ idx + 1 }}</span>
          <span>{{ sent }}</span>
        </div>
      </div>

      <!-- 封面 / 声波 / 加载态 -->
      <div v-else class="cover-section" @click="showTranscriptView = true">
        <div v-if="playerStore.isLoadingAudio" class="cover-card loading-cover">
          <van-loading type="spinner" size="40" color="var(--readaria-accent)" />
          <p class="loading-text">{{ $t('tts.generating') }}</p>
        </div>
        <template v-else>
          <img
            v-if="currentArticle?.cover"
            :src="currentArticle.cover"
            :alt="$t('common.cover')"
            class="cover-card cover-img"
            :class="{ 'is-playing': isActivelyPlaying }"
          />
          <div v-else class="cover-card placeholder-cover" :class="{ 'is-playing': isActivelyPlaying }">
            <div class="wave-shell">
              <div class="wave-ring"></div>
              <div class="wave-bars">
                <span></span><span></span><span></span><span></span><span></span>
              </div>
            </div>
          </div>
        </template>
      </div>

      <!-- 标题与来源 + 快捷发音人切换 -->
      <div class="article-info">
        <h1 class="title">{{ currentArticle?.title || $t('tts.noTitle') }}</h1>
        <div class="source-row">
          <p v-if="getSourceName(currentArticle?.source)" class="source">{{ getSourceName(currentArticle?.source) }}</p>
          <button type="button" class="voice-chip-btn" @click="showVoiceSheet = true">
            🎙️ {{ activeVoiceLabel }} ▾
          </button>
        </div>
      </div>

      <!-- 进度条（扩大移动端触摸热区 + 等宽数字防抖动 + 深浅主题自适应轨道） -->
      <div class="progress-section">
        <div class="slider-touch-wrap">
          <van-slider
            v-model="progressValue"
            @change="onSeek"
            :min="0"
            :max="100"
            bar-height="4px"
            button-size="18px"
            active-color="var(--readaria-accent)"
            inactive-color="var(--readaria-border)"
          />
        </div>
        <div class="time-info">
          <span>{{ formatTime(playerStore.currentTime) }}</span>
          <span>{{ formatTime(playerStore.totalTime) }}</span>
        </div>
      </div>

      <!-- 拇指区核心播控：上一篇 / -15s / 播放暂停 / +15s / 下一篇 -->
      <div class="main-controls">
        <button
          type="button"
          class="transport-btn secondary"
          :disabled="playerStore.currentIndex === 0"
          :aria-label="$t('player.previous')"
          @click="playPrevious"
        >
          <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor">
            <path d="M6 5h2v14H6V5zm3.5 7 8.5 6V6l-8.5 6z" />
          </svg>
        </button>

        <button
          type="button"
          class="transport-btn skip-btn"
          :disabled="playerStore.isLoadingAudio"
          aria-label="-15s"
          @click="skipBackward"
        >
          <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
            <path d="M3 3v5h5" />
          </svg>
          <span class="skip-num">15</span>
        </button>

        <button
          type="button"
          class="play-btn"
          :class="{ 'is-loading': playerStore.isLoadingAudio }"
          :disabled="playerStore.isLoadingAudio"
          :aria-label="playerStore.isPaused ? 'Play' : 'Pause'"
          @click="togglePlay"
        >
          <van-loading v-if="playerStore.isLoadingAudio" type="spinner" size="28" color="#fbf7f0" />
          <svg v-else-if="playerStore.isPaused" viewBox="0 0 24 24" width="30" height="30" fill="currentColor" class="play-icon-offset">
            <path d="M8 5.14v14l11-7-11-7z" />
          </svg>
          <svg v-else viewBox="0 0 24 24" width="28" height="28" fill="currentColor">
            <rect x="6" y="5" width="4.5" height="14" rx="1.5" />
            <rect x="13.5" y="5" width="4.5" height="14" rx="1.5" />
          </svg>
        </button>

        <button
          type="button"
          class="transport-btn skip-btn"
          :disabled="playerStore.isLoadingAudio"
          aria-label="+15s"
          @click="skipForward"
        >
          <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M21 12a9 9 0 1 1-3-6.7L21 8" />
            <path d="M21 3v5h-5" />
          </svg>
          <span class="skip-num">15</span>
        </button>

        <button
          type="button"
          class="transport-btn secondary"
          :disabled="playerStore.currentIndex >= playerStore.playlist.length - 1"
          :aria-label="$t('player.next')"
          @click="playNext"
        >
          <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor">
            <path d="M16 5h2v14h-2V5zM6 18l8.5-6L6 6v12z" />
          </svg>
        </button>
      </div>
    </main>

    <!-- 底部工具栏：倍速 / -5s 精听 / 睡眠定时 / 播放模式 / 播放列表 -->
    <footer class="utility-dock">
      <button type="button" class="dock-item" @click="showSpeedSheet = true">
        <span class="dock-badge">{{ formatRate(playerStore.playbackRate) }}</span>
        <span class="dock-label">{{ $t('tts.speed') }}</span>
      </button>

      <button type="button" class="dock-item" :disabled="playerStore.isLoadingAudio" @click="skipBackwardMicro">
        <span class="dock-badge">-5s</span>
        <span class="dock-label">轻回听</span>
      </button>

      <button type="button" class="dock-item" @click="cycleSleepTimer">
        <span class="dock-badge">{{ sleepLabel }}</span>
        <span class="dock-label">定时</span>
      </button>

      <button type="button" class="dock-item" @click="cycleMode">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="17 1 21 5 17 9" />
          <path d="M3 11V9a4 4 0 0 1 4-4h14" />
          <polyline points="7 23 3 19 7 15" />
          <path d="M21 13v2a4 4 0 0 1-4 4H3" />
        </svg>
        <span class="dock-label">{{ playModeLabel }}</span>
      </button>

      <button type="button" class="dock-item" @click="showPlaylist = true">
        <div class="dock-icon-wrap">
          <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <line x1="8" y1="6" x2="21" y2="6" />
            <line x1="8" y1="12" x2="21" y2="12" />
            <line x1="8" y1="18" x2="21" y2="18" />
            <line x1="3" y1="6" x2="3.01" y2="6" />
            <line x1="3" y1="12" x2="3.01" y2="12" />
            <line x1="3" y1="18" x2="3.01" y2="18" />
          </svg>
          <span v-if="playerStore.playlist.length > 0" class="dock-count">
            {{ playerStore.playlist.length }}
          </span>
        </div>
        <span class="dock-label">{{ $t('player.playlist') }}</span>
      </button>
    </footer>

    <!-- 发音人快捷切换抽屉 -->
    <van-popup
      v-model:show="showVoiceSheet"
      position="bottom"
      round
      safe-area-inset-bottom
    >
      <div class="sheet-wrap">
        <div class="sheet-handle"></div>
        <div class="sheet-header">
          <h3>选择朗读发音人</h3>
          <van-icon name="cross" size="18" @click="showVoiceSheet = false" />
        </div>
        <div class="voice-grid">
          <button
            v-for="v in voiceOptions"
            :key="v.id"
            type="button"
            class="speed-pill"
            :class="{ active: (playerStore.selectedVoiceId || 'jack') === v.id }"
            @click="selectVoice(v.id)"
          >
            {{ v.name }}
          </button>
        </div>
      </div>
    </van-popup>

    <!-- 倍速选择底部抽屉 -->
    <van-popup
      v-model:show="showSpeedSheet"
      position="bottom"
      round
      safe-area-inset-bottom
    >
      <div class="sheet-wrap">
        <div class="sheet-handle"></div>
        <div class="sheet-header">
          <h3>{{ $t('tts.speed') }}</h3>
          <van-icon name="cross" size="18" @click="showSpeedSheet = false" />
        </div>
        <div class="speed-grid">
          <button
            v-for="rate in speedOptions"
            :key="rate"
            type="button"
            class="speed-pill"
            :class="{ active: playerStore.playbackRate === rate }"
            @click="selectSpeed(rate)"
          >
            {{ rate }}x
          </button>
        </div>
      </div>
    </van-popup>

    <!-- 播放列表抽屉 -->
    <van-popup
      v-model:show="showPlaylist"
      position="bottom"
      :style="{ height: '65%' }"
      round
      safe-area-inset-bottom
    >
      <div class="playlist-sheet">
        <div class="sheet-handle"></div>
        <div class="playlist-header">
          <h3>{{ $t('player.playlist') }} ({{ playerStore.playlist.length }})</h3>
          <van-icon name="cross" size="18" @click="showPlaylist = false" />
        </div>
        <div class="playlist-content">
          <div
            v-for="(item, index) in playerStore.playlist"
            :key="item.url || item.id || index"
            class="playlist-item"
            :class="{ active: index === playerStore.currentIndex }"
            @click="playAtIndex(index)"
          >
            <div class="item-info">
              <span class="item-title">{{ item.title }}</span>
              <span class="item-source">{{ getSourceName(item.source) }}</span>
            </div>
            <span v-if="index === playerStore.currentIndex" class="item-progress">
              {{ Math.floor(playerStore.progress) }}%
            </span>
            <van-icon
              v-if="index === playerStore.currentIndex"
              name="volume-o"
              color="var(--readaria-accent)"
            />
          </div>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { showToast } from 'vant'
import { useArticleStore } from '@/stores/articleStore'
import { usePlayerStore } from '@/stores/playerStore'
import { useFeedStore } from '@/stores/feedStore'
import { resolveSourceName } from '@/utils/sourceName'
import { useSleepTimer } from '@/composables/useSleepTimer'
import { activateAudioSource, updateMediaSession, updateMediaSessionPosition } from '@/composables/useAudioCoordinator'
import { AppSegmented } from '@/components/ui'

const router = useRouter()
const articleStore = useArticleStore()
const playerStore = usePlayerStore()
const feedStore = useFeedStore()
const { t } = useI18n()
const { sleepLabel, cycleSleepTimer } = useSleepTimer(playerStore)

const speedOptions = [0.75, 0.85, 1.0, 1.25, 1.5, 2.0]
const voiceOptions = [
  { id: 'jack', name: 'Jack' },
  { id: 'rose', name: 'Rose' },
  { id: 'oliver', name: 'Oliver' },
  { id: 'emma', name: 'Emma' }
]
const showPlaylist = ref(false)
const showSpeedSheet = ref(false)
const showVoiceSheet = ref(false)
const showTranscriptView = ref(false)

const activeVoiceLabel = computed(() => {
  const id = playerStore.selectedVoiceId || 'jack'
  return voiceOptions.find((v) => v.id === id)?.name || id
})

function selectVoice(voiceId) {
  playerStore.setSelectedVoice?.(voiceId)
  showVoiceSheet.value = false
  showToast(`已切换发音人：${voiceOptions.find((v) => v.id === voiceId)?.name || voiceId}`)
}

// 确保订阅列表已加载，用于 source 名称映射
onMounted(async () => {
  if (feedStore.feeds.length === 0) {
    try {
      await feedStore.fetchFeeds()
    } catch (error) {
      console.error('加载订阅列表失败:', error)
    }
  }
})

// 从 source URL 提取订阅源名称
const getSourceName = (sourceUrl) => {
  if (!sourceUrl) return t('common.unknownSource')
  return resolveSourceName(feedStore.feeds, sourceUrl) || t('common.unknownSource')
}

const currentArticle = computed(() => playerStore.currentArticle)
const canOpenArticle = computed(() => !!currentArticle.value?.url)
const isActivelyPlaying = computed(
  () => playerStore.isPlaying && !playerStore.isPaused && !playerStore.isLoadingAudio
)

const playModeLabel = computed(() => {
  if (playerStore.playMode === 'single_once') return '只播一篇'
  if (playerStore.playMode === 'single_loop') return '单篇循环'
  return '列表连播'
})

const formatRate = (rate) => `${Number(rate) || 1}x`

// 进度条值 (0-100)
const progressValue = computed({
  get: () => playerStore.progress,
  set: (val) => {
    if (!Number.isFinite(playerStore.totalTime) || playerStore.totalTime <= 0) {
      return
    }
    const targetTime = (val / 100) * playerStore.totalTime
    playerStore.seekTo(targetTime)
  }
})

const formatTime = (seconds) => {
  if (!seconds || isNaN(seconds) || !Number.isFinite(seconds) || seconds < 0) {
    return '--:--'
  }
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

const goBack = () => {
  router.back()
}

const transcriptSentences = computed(() => {
  const raw = (currentArticle.value?.content || currentArticle.value?.summary || currentArticle.value?.title || '')
    .replace(/<[^>]+>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  if (!raw) return []
  return raw
    .split(/(?<=[.!?。！？])\s+/)
    .map((s) => s.trim())
    .filter(Boolean)
})

const activeTranscriptIndex = computed(() => {
  const list = transcriptSentences.value
  if (!list.length) return 0
  const ratio = Math.min(0.999, Math.max(0, (playerStore.progress || 0) / 100))
  return Math.floor(ratio * list.length)
})

watch(activeTranscriptIndex, (idx) => {
  if (showTranscriptView.value) {
    document.getElementById(`player-sent-${idx}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }
})

watch(
  () => [currentArticle.value?.title, isActivelyPlaying.value],
  () => {
    if (!currentArticle.value) return
    updateMediaSession({
      title: currentArticle.value.title || 'BlinkCast',
      artist: getSourceName(currentArticle.value.source),
      playbackState: isActivelyPlaying.value ? 'playing' : 'paused',
      onPlay: () => {
        if (playerStore.isPaused) playerStore.togglePlayPause()
      },
      onPause: () => {
        if (!playerStore.isPaused) playerStore.togglePlayPause()
      },
      onSeekBackward: () => playerStore.skipBackward(10),
      onSeekForward: () => playerStore.skipForward(10),
      onPrev: () => playerStore.playPrevious(),
      onNext: () => playerStore.playNext()
    })
  },
  { immediate: true }
)

watch(
  () => [playerStore.currentTime, playerStore.totalTime, playerStore.playbackRate],
  () => {
    updateMediaSessionPosition({
      duration: playerStore.totalTime,
      position: playerStore.currentTime,
      playbackRate: playerStore.playbackRate
    })
  }
)

const seekToSentence = (idx) => {
  const list = transcriptSentences.value
  if (!list.length || !Number.isFinite(playerStore.totalTime) || playerStore.totalTime <= 0) return
  const targetSec = (idx / list.length) * playerStore.totalTime
  playerStore.seekTo(targetSec)
}

const togglePlay = () => {
  if (playerStore.isPaused) activateAudioSource('article')
  playerStore.togglePlayPause()
}

const skipForward = () => {
  playerStore.skipForward(15)
}

const skipBackward = () => {
  playerStore.skipBackward(15)
}

const skipBackwardMicro = () => {
  playerStore.skipBackward(5)
}

const selectSpeed = (rate) => {
  playerStore.setPlaybackRate(rate)
  showSpeedSheet.value = false
}

const cycleMode = () => {
  playerStore.cyclePlayMode()
  showToast(playModeLabel.value)
}

const playNext = () => {
  playerStore.playNext()
}

const playPrevious = () => {
  playerStore.playPrevious()
}

const playAtIndex = (index) => {
  playerStore.playAtIndex(index)
  showPlaylist.value = false
}

const openArticle = () => {
  if (!currentArticle.value?.url) return
  const article = {
    ...currentArticle.value,
    url: currentArticle.value.url,
    title: currentArticle.value.title || t('tts.noTitle'),
    source: currentArticle.value.source || t('common.unknownSource')
  }

  try {
    articleStore.setCurrent(article)
  } catch (_) {}

  try {
    const articleKey = `article_${encodeURIComponent(article.url)}`
    sessionStorage.setItem(articleKey, JSON.stringify(article))
  } catch (_) {}

  if (playerStore.isPlaying && !playerStore.isPaused) {
    sessionStorage.setItem('tts_navigate_keep_playing', 'true')
  }

  router.push({
    name: 'article-detail',
    params: { id: encodeURIComponent(article.url) }
  })
}

const onSeek = (value) => {
  if (!Number.isFinite(playerStore.totalTime) || playerStore.totalTime <= 0) return
  const targetTime = (value / 100) * playerStore.totalTime
  playerStore.seekTo(targetTime)
}
</script>

<style scoped>
.tts-player-page {
  min-height: 100dvh;
  height: 100dvh;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, var(--readaria-paper) 0%, var(--readaria-stone) 100%);
  padding-top: env(safe-area-inset-top, 0px);
  padding-bottom: env(safe-area-inset-bottom, 0px);
  overflow: hidden;
  user-select: none;
}

/* 顶部透明导航栏 */
.player-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  min-height: 52px;
  flex-shrink: 0;
}

.topbar-btn {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--readaria-navy);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: background 0.15s ease, transform 0.12s ease;
}

.topbar-btn:active:not(:disabled) {
  background: var(--readaria-accent-soft);
  transform: scale(0.94);
}

.topbar-btn:disabled {
  opacity: 0.32;
}

.topbar-meta {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 0 8px;
}

.topbar-label {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--readaria-muted);
}

.topbar-source {
  font-size: 13px;
  font-weight: 600;
  color: var(--readaria-ink);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 主体区：自适应垂直分布，确保单屏无滚动 */
.player-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-evenly;
  padding: 4px 24px 12px;
}

.cover-section {
  display: flex;
  align-items: center;
  justify-content: center;
}

.cover-card {
  width: clamp(148px, 24dvh, 224px);
  height: clamp(148px, 24dvh, 224px);
  border-radius: 26px;
  transition: transform 0.35s ease, box-shadow 0.35s ease;
}

.cover-img {
  object-fit: cover;
  box-shadow: 0 16px 34px rgba(64, 45, 31, 0.14);
}

.cover-img.is-playing,
.placeholder-cover.is-playing {
  transform: scale(1.02);
  box-shadow: 0 22px 42px rgba(64, 45, 31, 0.18);
}

.placeholder-cover {
  background: radial-gradient(circle at center, var(--readaria-accent-soft), var(--readaria-surface));
  border: 1px solid var(--readaria-border);
  display: flex;
  align-items: center;
  justify-content: center;
}

.wave-shell {
  position: relative;
  width: 68%;
  height: 68%;
  display: grid;
  place-items: center;
}

.wave-ring {
  width: 100%;
  height: 100%;
  border-radius: 50%;
  border: 10px solid var(--readaria-border);
  box-shadow: 0 0 0 14px var(--readaria-accent-soft);
}

.wave-bars {
  position: absolute;
  display: flex;
  align-items: center;
  gap: 7px;
}

.wave-bars span {
  width: 7px;
  border-radius: 999px;
  background: linear-gradient(180deg, var(--readaria-accent), var(--readaria-accent-soft));
  animation: pulseBar 1.8s ease-in-out infinite;
  animation-play-state: paused;
}

.placeholder-cover.is-playing .wave-bars span {
  animation-play-state: running;
}

.wave-bars span:nth-child(1) { height: 14px; }
.wave-bars span:nth-child(2) { height: 26px; animation-delay: 0.12s; }
.wave-bars span:nth-child(3) { height: 20px; animation-delay: 0.24s; }
.wave-bars span:nth-child(4) { height: 30px; animation-delay: 0.36s; }
.wave-bars span:nth-child(5) { height: 16px; animation-delay: 0.48s; }

.loading-cover {
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
  box-shadow: var(--readaria-card-shadow);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
}

.loading-text {
  font-size: 13px;
  color: var(--readaria-muted);
  margin: 0;
}

/* 标题区 */
.article-info {
  text-align: center;
  padding: 0 4px;
}

.title {
  font-family: var(--readaria-serif);
  font-size: clamp(20px, 5.4vw, 25px);
  font-weight: 700;
  color: var(--readaria-ink);
  line-height: 1.24;
  margin: 0 0 6px;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.source {
  font-size: 13px;
  color: var(--readaria-muted);
  margin: 0;
}

/* 进度条 */
.progress-section {
  width: 100%;
}

.slider-touch-wrap {
  padding: 14px 2px 10px;
}

.time-info {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--readaria-muted);
}

/* 核心播控行：固定尺寸防挤压 */
.main-controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
  max-width: 340px;
  width: 100%;
  margin: 0 auto;
  padding: 4px 0;
}

.transport-btn {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--readaria-navy);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  position: relative;
  transition: background 0.15s ease, transform 0.12s ease;
}

.transport-btn:active:not(:disabled) {
  background: rgba(27, 41, 58, 0.08);
  transform: scale(0.92);
}

.transport-btn:disabled {
  opacity: 0.28;
}

.skip-btn {
  width: 52px;
  height: 52px;
}

.skip-num {
  position: absolute;
  font-size: 9px;
  font-weight: 700;
  line-height: 1;
  top: 53%;
  left: 50%;
  transform: translate(-50%, -50%);
  color: var(--readaria-navy);
  font-variant-numeric: tabular-nums;
}

.play-btn {
  width: 68px;
  height: 68px;
  border-radius: 50%;
  border: none;
  background: var(--readaria-cta-bg);
  color: var(--readaria-cta-fg);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 12px 26px rgba(27, 41, 58, 0.28);
  transition: transform 0.14s ease, box-shadow 0.14s ease, opacity 0.15s ease;
}

.play-btn:active:not(:disabled) {
  transform: scale(0.94);
  box-shadow: 0 6px 14px rgba(27, 41, 58, 0.22);
}

.play-btn.is-loading {
  opacity: 0.85;
}

.play-icon-offset {
  margin-left: 3px;
}

/* 底部工具栏 */
.utility-dock {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
  padding: 10px 16px 14px;
  border-top: 1px solid var(--readaria-border);
  background: var(--readaria-glass);
  backdrop-filter: blur(12px);
  flex-shrink: 0;
}

.dock-item {
  min-height: 48px;
  border: none;
  border-radius: 14px;
  background: transparent;
  color: var(--readaria-navy);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 6px 4px;
  transition: background 0.15s ease;
}

.dock-item:active:not(:disabled) {
  background: var(--readaria-accent-soft);
}

.dock-item:disabled {
  opacity: 0.35;
}

.dock-badge {
  font-size: 13px;
  font-weight: 700;
  line-height: 20px;
  font-variant-numeric: tabular-nums;
  color: var(--readaria-accent);
}

.dock-label {
  font-size: 11px;
  color: var(--readaria-muted);
  white-space: nowrap;
}

.dock-icon-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 20px;
}

.dock-count {
  position: absolute;
  top: -5px;
  right: -12px;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: var(--readaria-accent);
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
}

/* 底部抽屉通用样式 */
.sheet-wrap {
  padding: 10px 20px 24px;
  background: var(--readaria-surface);
}

.sheet-handle {
  width: 36px;
  height: 4px;
  border-radius: 999px;
  background: var(--readaria-border);
  margin: 0 auto 12px;
}

.sheet-header,
.playlist-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 0 14px;
}

.sheet-header h3,
.playlist-header h3 {
  font-size: 16px;
  font-weight: 600;
  color: var(--readaria-ink);
  margin: 0;
}

.speed-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.voice-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}

.speed-pill {
  height: 44px;
  border-radius: 12px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  transition: all 0.15s ease;
}

.speed-pill.active {
  background: var(--readaria-cta-bg);
  border-color: var(--readaria-cta-bg);
  color: var(--readaria-cta-fg);
}

.playlist-sheet {
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 10px 16px 0;
  background: var(--readaria-surface);
}

.playlist-header {
  border-bottom: 1px solid var(--readaria-border);
  flex-shrink: 0;
}

.playlist-content {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}

.playlist-item {
  display: flex;
  align-items: center;
  padding: 13px 8px;
  border-bottom: 1px solid var(--readaria-border);
  cursor: pointer;
  border-radius: 10px;
  transition: background 0.15s ease;
}

.playlist-item.active {
  background: rgba(199, 91, 57, 0.08);
}

.item-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow: hidden;
  padding-right: 10px;
}

.item-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--readaria-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-source {
  font-size: 12px;
  color: var(--readaria-muted);
}

.item-progress {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--readaria-accent);
  margin-right: 8px;
  flex-shrink: 0;
}

@keyframes pulseBar {
  0%, 100% { opacity: 0.48; transform: scaleY(0.84); }
  50% { opacity: 1; transform: scaleY(1.08); }
}

.view-mode-wrap {
  width: min(260px, 100%);
  margin: 0 auto 12px;
}

.source-row {
  margin-top: 6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
}

.voice-chip-btn {
  height: 26px;
  padding: 0 10px;
  border-radius: var(--radius-pill, 999px);
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.transcript-panel {
  width: 100%;
  max-width: 560px;
  height: clamp(200px, 34dvh, 320px);
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  padding: 12px;
  margin: 0 auto 12px;
  border-radius: 18px;
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-border);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.transcript-empty {
  text-align: center;
  color: var(--readaria-muted);
  font-size: 13px;
  margin: auto 0;
}

.transcript-line {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  font-family: var(--readaria-serif);
  font-size: 15px;
  line-height: 1.5;
  color: var(--readaria-muted);
  cursor: pointer;
  transition: background 0.18s ease, color 0.18s ease;
}

.transcript-line.active {
  background: var(--readaria-accent-soft);
  color: var(--readaria-ink);
  font-weight: 600;
}

.transcript-idx {
  font-family: inherit;
  font-size: 11px;
  font-weight: 700;
  color: var(--readaria-accent);
  min-width: 18px;
  margin-top: 3px;
}
</style>
