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
      <!-- 播放/暂停按钮 或 加载图标（左侧固定，扩大点击热区） -->
      <button
        type="button"
        class="play-toggle-btn"
        :style="{ background: themeColor }"
        :aria-label="isPaused ? 'Play' : 'Pause'"
        @click.stop="togglePlay"
      >
        <van-loading
          v-if="isLoading"
          type="spinner"
          size="16"
          color="#fbf7f0"
        />
        <svg v-else-if="isPaused" viewBox="0 0 24 24" width="16" height="16" fill="#fbf7f0" style="margin-left: 2px;">
          <path d="M8 5.14v14l11-7-11-7z" />
        </svg>
        <svg v-else viewBox="0 0 24 24" width="15" height="15" fill="#fbf7f0">
          <rect x="6" y="5" width="4.5" height="14" rx="1.2" />
          <rect x="13.5" y="5" width="4.5" height="14" rx="1.2" />
        </svg>
      </button>

      <!-- 标题（占满中间空间，不再被进度条挤压） -->
      <div class="player-title">
        {{ displayTitle }}
      </div>
    </div>

    <!-- 关闭按钮（扩大触摸热区） -->
    <button
      type="button"
      class="close-btn"
      aria-label="Close player"
      @click.stop="stopPlayer"
    >
      <van-icon name="cross" size="16" />
    </button>

    <!-- 贴底细进度条：不占用横向空间 -->
    <div class="bottom-progress-track">
      <div
        class="bottom-progress-fill"
        :style="{
          width: `${isLoading ? 0 : Math.min(100, Math.max(0, progressValue))}%`,
          background: themeColor
        }"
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

// 当前播放的类型（互斥保证同时只有一侧活跃，这里做防御性判断）
const itemType = computed(() => {
  if (dialoguePlayer.isActive) return 'dialogue'
  const podcastActive = podcastPlayer.isPlaying || podcastPlayer.isPaused || podcastPlayer.isLoading
  const articleActive =
    playerStore.isPlaying ||
    playerStore.isPaused ||
    playerStore.isLoadingAudio ||
    playerStore.isActivatingFallback
  // 如果双方都活跃（不应发生，但防御），以播客优先
  if (podcastActive) return 'podcast'
  if (articleActive) return 'article'
  return 'article'
})

// 是否显示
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

  // 在全屏播放器页隐藏
  if (route.path === '/player') return false

  // 文章详情页已经有内嵌 mini player，避免双层播放器条重叠
  if (route.name === 'article-detail') return false

  return articleActive || podcastActive
})

// 是否加载中
const isLoading = computed(() => {
  if (itemType.value === 'dialogue') return dialoguePlayer.isLoading
  if (itemType.value === 'podcast') return podcastPlayer.isLoading
  return playerStore.isLoadingAudio || playerStore.isActivatingFallback
})

// 是否暂停
const isPaused = computed(() => {
  if (itemType.value === 'dialogue') return !dialoguePlayer.isPlaying
  if (itemType.value === 'podcast') return podcastPlayer.isPaused
  return playerStore.isPaused
})

// 进度
const progressValue = computed(() => {
  if (itemType.value === 'dialogue') return dialoguePlayer.progress
  if (itemType.value === 'podcast') return podcastPlayer.progress
  return playerStore.progress
})

// 主题色
const themeColor = computed(() => {
  if (itemType.value === 'dialogue') return '#c75b39'
  return itemType.value === 'podcast' ? '#9a674f' : '#c75b39'
})

// 显示标题
const displayTitle = computed(() => {
  if (itemType.value === 'dialogue') {
    return `🎙️ ${dialoguePlayer.activeDialogue?.podcast_title || '双人播客'}`
  }
  if (itemType.value === 'podcast') {
    if (podcastPlayer.isLoading) return t('common.loading')
    return podcastPlayer.currentPodcast?.title || t('podcast.playing')
  }
  if (playerStore.isActivatingFallback) return t('tts.fallbackMode')
  if (playerStore.isLoadingAudio) return t('tts.generating')
  return playerStore.currentArticle?.title || t('tts.playing')
})

// 跳转到对应播放器页
const goToPlayer = () => {
  if (itemType.value === 'dialogue') {
    dialoguePlayer.isSheetOpen = true
    if (route.name !== 'curated-daily') {
      router.push({ name: 'curated-daily' })
    }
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

// 播放/暂停切换
const togglePlay = () => {
  if (itemType.value === 'dialogue') {
    dialoguePlayer.togglePlayPause()
  } else if (itemType.value === 'podcast') {
    podcastPlayer.togglePlayPause()
  } else {
    playerStore.togglePlayPause()
  }
}

// 停止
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
  height: 58px;
  background: rgba(255, 252, 248, 0.92);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border: 1px solid var(--readaria-border);
  border-radius: 18px;
  box-shadow: 0 12px 28px rgba(64, 45, 31, 0.14);
  z-index: 1000;
  display: flex;
  align-items: center;
  padding: 0 8px 0 10px;
  cursor: pointer;
  overflow: hidden;
  transition: transform 0.15s ease, box-shadow 0.2s ease;
}

.unified-floating-player:active {
  transform: scale(0.99);
}

.unified-floating-player.no-tabbar {
  bottom: calc(12px + env(safe-area-inset-bottom, 0px));
}

.unified-floating-player.podcast-theme {
  box-shadow: 0 12px 28px rgba(154, 103, 79, 0.18);
}

.player-content {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
}

.play-toggle-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: transform 0.12s ease;
}

.play-toggle-btn:active {
  transform: scale(0.92);
}

.player-title {
  flex: 1;
  min-width: 0;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--readaria-ink);
}

.close-btn {
  width: 38px;
  height: 38px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--readaria-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: background 0.15s ease, color 0.15s ease;
}

.close-btn:active {
  background: rgba(23, 33, 48, 0.08);
  color: var(--readaria-ink);
}

.bottom-progress-track {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 3px;
  background: rgba(23, 33, 48, 0.08);
}

.bottom-progress-fill {
  height: 100%;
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
    width: 380px;
    max-width: calc(100vw - 48px);
  }
}

:global(html[data-theme="dark"]) .unified-floating-player {
  background: rgba(24, 32, 44, 0.94);
  border-color: var(--readaria-border);
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45);
}
</style>
