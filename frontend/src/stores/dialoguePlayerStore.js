import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { speakSentenceAudio } from '@/api/omlx'
import {
  activateAudioSource,
  registerAudioSource,
  unlockAudioElement,
  updateMediaSession,
  updateMediaSessionPosition
} from '@/composables/useAudioCoordinator'
import {
  cacheAudioUrl,
  getCachedAudioObjectUrl,
  isAudioCached,
  removeCachedAudio
} from '@/utils/offlineAudioCache'

export const useDialoguePlayerStore = defineStore('dialoguePlayer', () => {
  const activeDialogue = ref(null)
  const activeTurnIndex = ref(0)
  const isPlaying = ref(false)
  const isPaused = ref(false)
  const isLoading = ref(false)
  const isPreparingScript = ref(false)
  const savedRate = parseFloat(localStorage.getItem('readaria_dialogue_rate') || '1')
  const playbackRate = ref(Number.isFinite(savedRate) && savedRate >= 0.7 && savedRate <= 2.0 ? savedRate : 1.0)
  const currentTime = ref(0)
  const duration = ref(0)
  const isSheetOpen = ref(false)
  const isCachingOffline = ref(false)
  const offlineCachedFlag = ref(false)

  let audioEl = null
  let offlineBlobUrl = null
  const turnAudioCache = new Map()

  function primeAudioGesture() {
    const el = ensureAudioEl()
    unlockAudioElement(el)
  }

  function seekToPercent(pct) {
    if (isTurnStreaming.value) {
      const turns = activeDialogue.value?.turns || []
      if (!turns.length) return
      const idx = Math.min(turns.length - 1, Math.max(0, Math.floor((pct / 100) * turns.length)))
      playStreamingTurn(idx)
      return
    }
    const el = ensureAudioEl()
    if (!Number.isFinite(el.duration) || el.duration <= 0) return
    el.currentTime = (Math.min(100, Math.max(0, pct)) / 100) * el.duration
  }

  const isTurnStreaming = computed(() => Boolean(activeDialogue.value && !activeDialogue.value.audio_url))
  const isActive = computed(() => Boolean(activeDialogue.value && (isPlaying.value || isPaused.value || isLoading.value)))
  const progress = computed(() => {
    if (isTurnStreaming.value) {
      const total = activeDialogue.value?.turns?.length || 1
      return Math.round(((activeTurnIndex.value + 1) / total) * 100)
    }
    if (!duration.value || duration.value <= 0) return 0
    return Math.min(100, Math.max(0, (currentTime.value / duration.value) * 100))
  })

  function ensureAudioEl() {
    if (audioEl) return audioEl
    audioEl = new Audio()
    audioEl.preload = 'auto'
    audioEl.addEventListener('timeupdate', () => {
      currentTime.value = audioEl.currentTime || 0
      duration.value = Number.isFinite(audioEl.duration) ? audioEl.duration : 0
      updateMediaSessionPosition({
        duration: duration.value,
        position: currentTime.value,
        playbackRate: playbackRate.value
      })
      if (!isTurnStreaming.value) {
        const turns = activeDialogue.value?.turns || []
        const ms = Math.round(currentTime.value * 1000)
        const matched = turns.find(
          (t) => typeof t.start_ms === 'number' && ms >= t.start_ms && ms < (t.end_ms || t.start_ms + 5000)
        )
        if (matched && matched.index !== activeTurnIndex.value) {
          activeTurnIndex.value = matched.index
        }
      }
    })
    audioEl.addEventListener('play', () => {
      isPlaying.value = true
      isPaused.value = false
      syncMediaSession('playing')
    })
    audioEl.addEventListener('pause', () => {
      isPlaying.value = false
      if (activeDialogue.value) isPaused.value = true
      syncMediaSession('paused')
    })
    audioEl.addEventListener('ended', () => {
      if (isTurnStreaming.value) {
        const turns = activeDialogue.value?.turns || []
        if (activeTurnIndex.value + 1 < turns.length) {
          playStreamingTurn(activeTurnIndex.value + 1)
          return
        }
      }
      isPlaying.value = false
      isPaused.value = true
    })
    return audioEl
  }

  function syncMediaSession(state = 'playing') {
    if (!activeDialogue.value) return
    updateMediaSession({
      title: activeDialogue.value.podcast_title || 'BlinkCast 双人播客',
      artist: 'Jack & Rose · BlinkCast',
      playbackState: state,
      onPlay: () => resume(),
      onPause: () => pause(),
      onSeekBackward: () => seekRelative(-10),
      onSeekForward: () => seekRelative(10),
      onPrev: () => stepTurn(-1),
      onNext: () => stepTurn(1)
    })
  }

  function clearTurnCache() {
    for (const url of turnAudioCache.values()) {
      URL.revokeObjectURL(url)
    }
    turnAudioCache.clear()
  }

  async function fetchTurnUrl(turn) {
    const lang = activeDialogue.value?.lang || (/[\u4e00-\u9fff]{3,}/.test(turn.text || '') ? 'zh' : 'en')
    const key = `${activeDialogue.value?.cache_key || 'dlg'}:${lang}:${turn.index}:${turn.speaker}`
    if (turnAudioCache.has(key)) return turnAudioCache.get(key)
    const blob = await speakSentenceAudio(turn.text, turn.speaker === 'jack' ? 'jack' : 'rose', lang)
    const url = URL.createObjectURL(blob instanceof Blob ? blob : new Blob([blob], { type: 'audio/mpeg' }))
    turnAudioCache.set(key, url)
    return url
  }

  async function playStreamingTurn(index) {
    const turns = activeDialogue.value?.turns || []
    if (!turns[index]) return
    activateAudioSource('dialogue')
    activeTurnIndex.value = index
    isLoading.value = true
    try {
      const url = await fetchTurnUrl(turns[index])
      const el = ensureAudioEl()
      el.src = url
      el.playbackRate = playbackRate.value
      await el.play()
      if (turns[index + 1]) fetchTurnUrl(turns[index + 1]).catch(() => {})
      if (turns[index + 2]) fetchTurnUrl(turns[index + 2]).catch(() => {})
    } finally {
      isLoading.value = false
    }
  }

  async function startDialogue(dialogue, openSheet = true) {
    activateAudioSource('dialogue')
    clearTurnCache()
    activeDialogue.value = dialogue
    activeTurnIndex.value = 0
    isSheetOpen.value = openSheet
    currentTime.value = 0
    duration.value = 0

    const el = ensureAudioEl()
    if (offlineBlobUrl) {
      URL.revokeObjectURL(offlineBlobUrl)
      offlineBlobUrl = null
    }
    const cacheKey = dialogue?.cache_key || ''
    offlineCachedFlag.value = cacheKey ? isAudioCached(cacheKey) : false

    if (dialogue?.audio_url) {
      const localUrl = cacheKey ? await getCachedAudioObjectUrl(cacheKey) : null
      if (localUrl) {
        offlineBlobUrl = localUrl
        el.src = localUrl
      } else {
        el.src = dialogue.audio_url
      }
      el.playbackRate = playbackRate.value
      isLoading.value = true
      try {
        await el.play()
      } finally {
        isLoading.value = false
      }
    } else if (dialogue?.turns?.length) {
      await playStreamingTurn(0)
    }
  }

  function seekToTurn(turn) {
    if (!activeDialogue.value) return
    if (isTurnStreaming.value) {
      playStreamingTurn(turn.index)
      return
    }
    const el = ensureAudioEl()
    activeTurnIndex.value = turn.index
    if (typeof turn.start_ms === 'number') {
      el.currentTime = turn.start_ms / 1000
      el.playbackRate = playbackRate.value
      el.play().catch(() => {})
    }
  }

  function stepTurn(delta) {
    const turns = activeDialogue.value?.turns || []
    if (!turns.length) return
    const next = Math.min(Math.max(0, activeTurnIndex.value + delta), turns.length - 1)
    seekToTurn(turns[next])
  }

  function seekRelative(seconds) {
    const el = ensureAudioEl()
    if (!Number.isFinite(el.duration) || el.duration <= 0) return
    el.currentTime = Math.min(Math.max(0, (el.currentTime || 0) + seconds), el.duration)
  }

  function pause() {
    audioEl?.pause()
  }

  function resume() {
    if (!activeDialogue.value) return
    activateAudioSource('dialogue')
    const el = ensureAudioEl()
    el.playbackRate = playbackRate.value
    el.play().catch(() => {})
  }

  function togglePlayPause() {
    if (isPlaying.value) {
      pause()
    } else {
      resume()
    }
  }

  function cycleSpeed() {
    const speeds = [0.8, 1.0, 1.25, 1.5]
    const idx = speeds.indexOf(playbackRate.value)
    playbackRate.value = speeds[(idx + 1) % speeds.length]
    try { localStorage.setItem('readaria_dialogue_rate', String(playbackRate.value)) } catch {}
    if (audioEl) audioEl.playbackRate = playbackRate.value
    return playbackRate.value
  }

  async function toggleOfflineCache() {
    const dlg = activeDialogue.value
    if (!dlg?.cache_key || !dlg?.audio_url || isCachingOffline.value) return false
    if (offlineCachedFlag.value) {
      await removeCachedAudio(dlg.cache_key)
      offlineCachedFlag.value = false
      return false
    }
    isCachingOffline.value = true
    try {
      await cacheAudioUrl(dlg.cache_key, dlg.audio_url, dlg.podcast_title || '')
      offlineCachedFlag.value = true
      return true
    } finally {
      isCachingOffline.value = false
    }
  }

  function stop() {
    if (audioEl) {
      audioEl.pause()
      audioEl.src = ''
    }
    clearTurnCache()
    activeDialogue.value = null
    activeTurnIndex.value = 0
    isPlaying.value = false
    isPaused.value = false
    isLoading.value = false
    isSheetOpen.value = false
  }

  registerAudioSource('dialogue', () => pause())

  return {
    activeDialogue,
    activeTurnIndex,
    isPlaying,
    isPaused,
    isLoading,
    isPreparingScript,
    isActive,
    isTurnStreaming,
    playbackRate,
    isCachingOffline,
    offlineCachedFlag,
    currentTime,
    duration,
    progress,
    isSheetOpen,
    primeAudioGesture,
    startDialogue,
    seekToTurn,
    seekToPercent,
    stepTurn,
    seekRelative,
    pause,
    resume,
    togglePlayPause,
    cycleSpeed,
    toggleOfflineCache,
    stop
  }
})
