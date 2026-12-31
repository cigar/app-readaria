<template>
  <div
    v-if="isVisible"
    class="unified-floating-player"
    :class="[
      { 'no-tabbar': route.meta.hideTabbar },
      itemType === 'podcast' ? 'podcast-theme' : 'article-theme'
    ]"
    @click="goToPlayer"
  >
    <div class="player-content">
      <!-- 播放/暂停按钮 或 加载图标 -->
      <button
        type="button"
        class="play-toggle-btn"
        :aria-label="isPaused ? 'Play' : 'Pause'"
        @click.stop="togglePlay"
      >
        <van-loading
          v-if="isLoading"
          type="spinner"
          size="16"
          color="#fffaf3"
        />
        <svg v-else-if="isPaused" viewBox="0 0 24 24" width="16" height="16" fill="#fffaf3" style="margin-left: 2px;">
          <path d="M8 5.14v14l11-7-11-7z" />
        </svg>
        <svg v-else viewBox="0 0 24 24" width="15" height="15" fill="#fffaf3">
          <rect x="6" y="5" width="4.5" height="14" rx="1.2" />
          <rect x="13.5" y="5" width="4.5" height="14" rx="1.2" />
        </svg>
      </button>

      <!-- 标题 + 实时进度副标题 -->
      <div class="player-meta">
        <div class="player-title-row">
          <span v-if="!isPaused && !isLoading" class="eq-bars" aria-hidden="true">
            <span></span><span></span><span></span>
          </span>
          <span class="player-title">{{ displayTitle }}</span>
        </div>
        <div class="player-sub">{{ subtitleText }}</div>
      </div>
    </div>

    <!-- 快捷回退（不用进全屏就能重听漏掉的一句） -->
    <button
      type="button"
      class="mini-action-btn"
      :aria-label="itemType === 'dialogue' ? '-5s' : '-15s'"
      @click.stop="quickRewind"
    >
      {{ itemType === 'dialogue' ? '-5s' : '-15s' }}
    </button>

    <!-- 关闭按钮 -->
    <button
      type="button"
      class="close-btn"
      aria-label="Close player"
      @click.stop="stopPlayer"
    >
      <van-icon name="cross" size="15" />
    </button>

    <!-- 贴底细进度条 -->
    <div class="bottom-progress-track">
      <div
        class="bottom-progress-fill"
        :style="{ width: `${isLoading ? 0 : Math.min(100, Math.max(0, progressValue))}%` }"
      ></div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { usePlayerStore } from '@/stores/playerStore'
import { usePodcastPlayerStore } from '@/stores/podcastPlayerStore'
import { useDialoguePlayerStore } from '@/stores/dialoguePlayerStore'

const { t } = useI18n()
const router = useRouter()
const route = useRoute()
const playerStore = usePlayerStore()
const podcastPlayer = usePodcastPlayerStore()
const dialoguePlayer = useDialoguePlayerStore()

const itemType = computed(() => {
  if (dialoguePlayer.isActive) return 'dialogue'
  const podcastActive = podcastPlayer.isPlaying || podcastPlayer.isPaused || podcastPlayer.isLoading
  const articleActive =
    playerStore.isPlaying ||
    playerStore.isPaused ||
    playerStore.isLoadingAudio ||
    playerStore.isActivatingFallback
  if (podcastActive) return 'podcast'
  if (articleActive) return 'article'
  return 'article'
})

const isVisible = computed(() => {
  if (dialoguePlayer.isActive) {
    return !dialoguePlayer.isSheetOpen
  }
  const articleActive =
    playerStore.isPlaying ||
    playerStore.isPaused ||
    playerStore.isLoadingAudio ||
    playerStore.isActivatingFallback
  const podcastActive = podcastPlayer.isPlaying || podcastPlayer.isPaused || podcastPlayer.isLoading

  if (route.path === '/player') return false
  if (route.name === 'article-detail') return false

  return articleActive || podcastActive
})

const isLoading = computed(() => {
  if (itemType.value === 'dialogue') return dialoguePlayer.isLoading
  if (itemType.value === 'podcast') return podcastPlayer.isLoading
  return playerStore.isLoadingAudio || playerStore.isActivatingFallback
})

const isPaused = computed(() => {
  if (itemType.value === 'dialogue') return !dialoguePlayer.isPlaying
  if (itemType.value === 'podcast') return podcastPlayer.isPaused
  return playerStore.isPaused
})

const progressValue = computed(() => {
  if (itemType.value === 'dialogue') return dialoguePlayer.progress
  if (itemType.value === 'podcast') return podcastPlayer.progress
  return playerStore.progress
})

const formatClock = (sec) => {
  const s = Math.max(0, Math.floor(Number(sec) || 0))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m}:${String(r).padStart(2, '0')}`
}

const displayTitle = computed(() => {
  if (itemType.value === 'dialogue') {
    return dialoguePlayer.activeDialogue?.podcast_title || '双人播客'
  }
  if (itemType.value === 'podcast') {
    if (podcastPlayer.isLoading) return t('common.loading')
    return podcastPlayer.currentPodcast?.title || t('podcast.playing')
  }
  if (playerStore.isActivatingFallback) return t('tts.fallbackMode')
  if (playerStore.isLoadingAudio) return t('tts.generating')
  return playerStore.currentArticle?.title || t('tts.playing')
})

const subtitleText = computed(() => {
  if (isLoading.value) return '正在准备音频...'
  if (itemType.value === 'dialogue') {
    const cur = formatClock(dialoguePlayer.currentTime)
    const dur = dialoguePlayer.duration > 0 ? ` / ${formatClock(dialoguePlayer.duration)}` : ''
    return `🎙️ 双人播客 · ${cur}${dur} · ${dialoguePlayer.playbackRate}x`
  }
  if (itemType.value === 'podcast') {
    return `🎧 播客 · ${formatClock(podcastPlayer.currentTime)} / ${formatClock(podcastPlayer.duration)}`
  }
  const cur = formatClock(playerStore.currentTime)
  const dur = playerStore.totalTime > 0 ? ` / ${formatClock(playerStore.totalTime)}` : ''
  return `${cur}${dur} · ${playerStore.playbackRate || 1}x`
})

const goToPlayer = () => {
  if (itemType.value === 'dialogue') {
    // 全局已挂载 DialoguePodcastSheet，原地展开，不再打断当前页面
    dialoguePlayer.isSheetOpen = true
    return
  }
  if (itemType.value === 'podcast') {
    if (podcastPlayer.currentPodcast?.id) {
      const targetPath = `/podcasts/${podcastPlayer.currentPodcast.id}`
      if (route.path !== targetPath) {
        router.push({ name: 'podcast-detail', params: { id: podcastPlayer.currentPodcast.id } })
      }
    }
  } else {
    if (route.path !== '/player') {
      router.push('/player')
    }
  }
}

const togglePlay = () => {
  if (itemType.value === 'dialogue') {
    dialoguePlayer.togglePlayPause()
  } else if (itemType.value === 'podcast') {
    podcastPlayer.togglePlayPause()
  } else {
    playerStore.togglePlayPause()
  }
}

const quickRewind = () => {
  if (itemType.value === 'dialogue') {
    dialoguePlayer.seekRelative(-5)
  } else if (itemType.value === 'podcast') {
    if (typeof podcastPlayer.seek === 'function') {
      podcastPlayer.seek(Math.max(0, (podcastPlayer.currentTime || 0) - 15))
    }
  } else if (typeof playerStore.seek === 'function') {
    playerStore.seek(Math.max(0, (playerStore.currentTime || 0) - 15))
  }
}

const stopPlayer = () => {
  if (itemType.value === 'dialogue') {
    dialoguePlayer.stop()
  } else if (itemType.value === 'podcast') {
    podcastPlayer.stop()
  } else {
    playerStore.stop()
  }
}
</script>

<style scoped>
.unified-floating-player {
  position: fixed;
  bottom: calc(60px + env(safe-area-inset-bottom, 0px));
  left: 12px;
  right: 12px;
  height: 62px;
  background: var(--readaria-glass);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  border: 1px solid var(--readaria-border);
  border-radius: var(--radius-lg, 22px);
  box-shadow: var(--readaria-card-shadow);
  z-index: 1000;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 8px 0 10px;
  cursor: pointer;
  overflow: hidden;
  isolation: isolate;
  transition: transform 0.15s ease, box-shadow 0.2s ease;
}

.unified-floating-player:active {
  transform: scale(0.99);
}

.unified-floating-player.no-tabbar {
  bottom: calc(12px + env(safe-area-inset-bottom, 0px));
}

.player-content {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
}

.play-toggle-btn {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: none;
  background: var(--readaria-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(199, 91, 57, 0.28);
  transition: transform 0.12s ease;
}

.play-toggle-btn:active {
  transform: scale(0.92);
}

.player-meta {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.player-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.eq-bars {
  display: inline-flex;
  align-items: flex-end;
  gap: 2px;
  height: 11px;
  flex-shrink: 0;
}

.eq-bars span {
  width: 2.5px;
  border-radius: 2px;
  background: var(--readaria-accent);
  animation: mini-eq 0.9s ease-in-out infinite;
}

.eq-bars span:nth-child(1) { height: 5px; animation-delay: 0s; }
.eq-bars span:nth-child(2) { height: 10px; animation-delay: 0.18s; }
.eq-bars span:nth-child(3) { height: 7px; animation-delay: 0.36s; }

@keyframes mini-eq {
  0%, 100% { transform: scaleY(0.45); }
  50% { transform: scaleY(1); }
}

.player-title {
  flex: 1;
  min-width: 0;
  font-size: 13.5px;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--readaria-ink);
}

.player-sub {
  font-size: 11px;
  color: var(--readaria-muted);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mini-action-btn {
  height: 30px;
  padding: 0 8px;
  border-radius: var(--radius-pill, 999px);
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
  cursor: pointer;
}

.mini-action-btn:active {
  transform: scale(0.94);
}

.close-btn {
  width: 34px;
  height: 34px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--readaria-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}

.close-btn:active {
  background: var(--readaria-accent-soft);
  color: var(--readaria-ink);
}

.bottom-progress-track {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 3px;
  background: var(--readaria-border);
}

.bottom-progress-fill {
  height: 100%;
  background: var(--readaria-accent);
  transition: width 0.25s linear;
}

@media (min-width: 640px) and (max-width: 1023px) {
  .unified-floating-player {
    left: 50%;
    right: auto;
    transform: translateX(-50%);
    width: min(560px, calc(100vw - 32px));
  }
  .unified-floating-player:active {
    transform: translateX(-50%) scale(0.99);
  }
}

@media (min-width: 1024px) {
  .unified-floating-player,
  .unified-floating-player.no-tabbar {
    left: auto;
    right: 24px;
    bottom: 24px;
    width: 420px;
    max-width: calc(100vw - 48px);
  }
}
</style>
