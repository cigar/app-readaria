const CACHE_NAME = 'blinkcast-offline-audio-v1'
const INDEX_KEY = 'blinkcast_offline_audio_index'

function readIndex() {
  try {
    return JSON.parse(localStorage.getItem(INDEX_KEY) || '{}')
  } catch {
    return {}
  }
}

function writeIndex(idx) {
  try {
    localStorage.setItem(INDEX_KEY, JSON.stringify(idx))
  } catch {}
}

function buildCacheUrl(key) {
  return `${window.location.origin}/__offline_audio__/${encodeURIComponent(key)}`
}

export function isOfflineCacheSupported() {
  return typeof window !== 'undefined' && 'caches' in window
}

export function isAudioCached(key) {
  if (!key) return false
  const idx = readIndex()
  return Boolean(idx[key])
}

export async function cacheAudioUrl(key, audioUrl, title = '') {
  if (!isOfflineCacheSupported() || !key || !audioUrl) return false
  const resp = await fetch(audioUrl, { credentials: 'include' })
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
  const clone = resp.clone()
  const cache = await caches.open(CACHE_NAME)
  await cache.put(buildCacheUrl(key), clone)
  const idx = readIndex()
  idx[key] = { title, cachedAt: Date.now() }
  writeIndex(idx)
  return true
}

export async function getCachedAudioObjectUrl(key) {
  if (!isOfflineCacheSupported() || !key) return null
  try {
    const cache = await caches.open(CACHE_NAME)
    const match = await cache.match(buildCacheUrl(key))
    if (!match) return null
    const blob = await match.blob()
    return URL.createObjectURL(blob)
  } catch {
    return null
  }
}

export function listCachedAudios() {
  const idx = readIndex()
  return Object.entries(idx)
    .map(([key, meta]) => ({
      key,
      title: meta?.title || key,
      cachedAt: meta?.cachedAt || 0
    }))
    .sort((a, b) => b.cachedAt - a.cachedAt)
}

export async function removeCachedAudio(key) {
  if (!isOfflineCacheSupported() || !key) return
  try {
    const cache = await caches.open(CACHE_NAME)
    await cache.delete(buildCacheUrl(key))
  } catch {}
  const idx = readIndex()
  delete idx[key]
  writeIndex(idx)
}
