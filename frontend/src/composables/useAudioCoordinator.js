/**
 * Global Audio Coordinator + Media Session API helper.
 * Ensures only one audio source plays at a time across Article TTS,
 * NotebookLM Dialogue / Morning Briefing, and Inline Study / Bilingual audio,
 * while syncing lock-screen, AirPods, and keyboard media controls.
 */

const activeSources = new Map()

export function registerAudioSource(id, pauseFn) {
  if (typeof pauseFn === 'function') {
    activeSources.set(id, pauseFn)
  }
}

export function unregisterAudioSource(id) {
  activeSources.delete(id)
}

export function activateAudioSource(id) {
  for (const [key, pauseFn] of activeSources.entries()) {
    if (key !== id) {
      try {
        pauseFn()
      } catch {
        // non-blocking
      }
    }
  }
}

export function updateMediaSession({
  title = 'BlinkCast',
  artist = 'Readaria',
  album = 'BlinkCast English',
  artworkUrl = '/pwa-512x512.png',
  playbackState = 'playing',
  onPlay = null,
  onPause = null,
  onSeekBackward = null,
  onSeekForward = null,
  onPrev = null,
  onNext = null
} = {}) {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return
  try {
    const ms = navigator.mediaSession
    if (typeof MediaMetadata !== 'undefined') {
      ms.metadata = new MediaMetadata({
        title,
        artist,
        album,
        artwork: artworkUrl ? [{ src: artworkUrl, sizes: '512x512', type: 'image/png' }] : []
      })
    }
    ms.playbackState = playbackState

    const setHandler = (action, fn) => {
      try {
        ms.setActionHandler(action, fn || null)
      } catch {
        // unsupported action in this browser
      }
    }
    setHandler('play', onPlay)
    setHandler('pause', onPause)
    setHandler('seekbackward', onSeekBackward)
    setHandler('seekforward', onSeekForward)
    setHandler('previoustrack', onPrev)
    setHandler('nexttrack', onNext)
  } catch {
    // non-blocking
  }
}

export function updateMediaSessionPosition({ duration = 0, position = 0, playbackRate = 1 } = {}) {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return
  try {
    if (
      typeof navigator.mediaSession.setPositionState === 'function' &&
      Number.isFinite(duration) &&
      duration > 0
    ) {
      navigator.mediaSession.setPositionState({
        duration,
        playbackRate: Number.isFinite(playbackRate) && playbackRate > 0 ? playbackRate : 1,
        position: Math.min(Math.max(0, position || 0), duration)
      })
    }
  } catch {
    // non-blocking
  }
}
