<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { fetchDemoPodcastAudio } from './api'
import { demoApiBaseUrl } from './config'

const copy = {
  en: {
    listen: 'Listen',
    pause: 'Pause',
    loading: 'Loading…',
    progress: 'Podcast progress',
    audioError: 'Audio is unavailable right now. Please try again later.',
    audioUnsupported: 'Your browser does not support audio playback.',
  },
  zh: {
    listen: '收听',
    pause: '暂停',
    loading: '加载中…',
    progress: '播客播放进度',
    audioError: '音频暂时无法播放，请稍后重试。',
    audioUnsupported: '你的浏览器不支持音频播放。',
  },
}

const props = defineProps({
  podcast: {
    type: Object,
    required: true,
  },
  language: {
    type: String,
    default: 'en',
  },
})

const audioElement = ref(null)
const audioSource = ref('')
const isPlaying = ref(false)
const isLoading = ref(false)
const loadError = ref(false)
const needsAudioRefresh = ref(false)
const currentTime = ref(0)
const duration = ref(Number.isFinite(Number(props.podcast.duration)) ? Number(props.podcast.duration) : 0)

const text = computed(() => copy[props.language === 'zh' ? 'zh' : 'en'])

function resolveAudioUrl(path) {
  if (/^https?:\/\//.test(path)) return path
  return `${demoApiBaseUrl}${path.startsWith('/') ? path : `/${path}`}`
}

async function togglePlayback() {
  const audio = audioElement.value
  if (!audio || isLoading.value) return

  if (isPlaying.value) {
    audio.pause()
    return
  }

  isLoading.value = true
  loadError.value = false

  try {
    if (!audioSource.value || needsAudioRefresh.value) {
      const data = await fetchDemoPodcastAudio(props.podcast.share_token)
      if (!data.audio_url) throw new Error('Missing demo podcast audio URL')
      audioSource.value = resolveAudioUrl(data.audio_url)
      needsAudioRefresh.value = false
      await nextTick()
      audio.load()
    }
    await audio.play()
  } catch (_) {
    isPlaying.value = false
    loadError.value = true
  } finally {
    isLoading.value = false
  }
}

function seek(event) {
  const audio = audioElement.value
  if (!audio || !audioSource.value) return
  const time = Number(event.target.value)
  audio.currentTime = time
  currentTime.value = time
}

function updateProgress() {
  currentTime.value = audioElement.value?.currentTime || 0
}

function updateDuration() {
  const audioDuration = audioElement.value?.duration
  if (Number.isFinite(audioDuration) && audioDuration > 0) duration.value = audioDuration
}

function formatTime(seconds) {
  const total = Number.isFinite(Number(seconds)) ? Math.max(0, Math.floor(Number(seconds))) : 0
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

function handleAudioError() {
  isPlaying.value = false
  loadError.value = true
  needsAudioRefresh.value = true
}

onBeforeUnmount(() => {
  audioElement.value?.pause()
})
</script>

<template>
  <div class="demo-player">
    <div class="player-controls">
      <button
        type="button"
        class="play-button"
        :disabled="isLoading"
        :aria-label="isPlaying ? text.pause : text.listen"
        @click="togglePlayback"
      >
        <span class="play-icon" aria-hidden="true">{{ isPlaying ? 'Ⅱ' : '▶' }}</span>
        <span>{{ isLoading ? text.loading : (isPlaying ? text.pause : text.listen) }}</span>
      </button>

      <div class="timeline">
        <input
          type="range"
          min="0"
          :max="duration || 0"
          step="0.1"
          :value="currentTime"
          :disabled="!audioSource || !duration"
          :aria-label="text.progress"
          @input="seek"
        >
        <div class="time-display" aria-live="off">
          <span>{{ formatTime(currentTime) }}</span>
          <span>{{ formatTime(duration) }}</span>
        </div>
      </div>
    </div>

    <p v-if="loadError" class="player-error" role="alert">{{ text.audioError }}</p>

    <audio
      ref="audioElement"
      preload="none"
      :src="audioSource || undefined"
      @play="isPlaying = true"
      @pause="isPlaying = false"
      @timeupdate="updateProgress"
      @loadedmetadata="updateDuration"
      @ended="isPlaying = false"
      @error="handleAudioError"
    >
      {{ text.audioUnsupported }}
    </audio>
  </div>
</template>

<style scoped>
.demo-player {
  padding: 18px 20px;
  border: 1px solid rgba(27, 41, 58, 0.14);
  border-radius: 6px;
  background: var(--readaria-accent-soft);
}

.player-controls {
  display: flex;
  align-items: center;
  gap: 18px;
}

.play-button {
  display: inline-flex;
  min-width: 104px;
  align-items: center;
  justify-content: center;
  gap: 9px;
  padding: 11px 16px;
  border: 0;
  border-radius: 4px;
  background: var(--readaria-navy);
  color: var(--readaria-paper);
  font: inherit;
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
}

.play-button:disabled {
  cursor: wait;
  opacity: 0.65;
}

.play-icon {
  width: 12px;
  color: var(--readaria-paper);
  font-size: 12px;
  text-align: center;
}

.timeline {
  min-width: 0;
  flex: 1;
}

.timeline input {
  display: block;
  width: 100%;
  height: 4px;
  margin: 8px 0;
  accent-color: var(--readaria-accent);
  cursor: pointer;
}

.timeline input:disabled {
  cursor: default;
  opacity: 0.55;
}

.time-display {
  display: flex;
  justify-content: space-between;
  color: rgba(27, 41, 58, 0.65);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.player-error {
  margin: 12px 0 0;
  color: #a13224;
  font-size: 12px;
  line-height: 1.5;
}

audio {
  display: none;
}

@media (max-width: 520px) {
  .demo-player { padding: 16px; }
  .player-controls { align-items: flex-start; gap: 14px; }
  .play-button { min-width: 88px; padding: 10px 12px; }
}
</style>
