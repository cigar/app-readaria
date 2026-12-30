import { computed, ref } from 'vue'
import { showToast } from 'vant'

const remainingSeconds = ref(0)
const activeMinutes = ref(0)
let timerId = null

function clearTimer() {
  if (timerId) {
    clearInterval(timerId)
    timerId = null
  }
  remainingSeconds.value = 0
  activeMinutes.value = 0
}

function pauseAllPlayback(playerStore) {
  try {
    if (playerStore && typeof playerStore.pause === 'function') {
      playerStore.pause()
    }
  } catch {
    // non-blocking
  }
  if (typeof document !== 'undefined') {
    document.querySelectorAll('audio').forEach((el) => {
      try {
        el.pause()
      } catch {
        // ignore
      }
    })
  }
}

export function useSleepTimer(playerStore = null) {
  const setSleepMinutes = (minutes) => {
    clearTimer()
    if (!minutes || minutes <= 0) {
      showToast('已关闭睡眠定时')
      return
    }
    activeMinutes.value = minutes
    remainingSeconds.value = minutes * 60
    showToast(`已开启睡眠定时：${minutes} 分钟后自动暂停`)
    timerId = setInterval(() => {
      if (remainingSeconds.value <= 1) {
        clearTimer()
        pauseAllPlayback(playerStore)
        showToast('睡眠定时已到，已自动暂停播放')
      } else {
        remainingSeconds.value -= 1
      }
    }, 1000)
  }

  const cycleSleepTimer = () => {
    const presets = [0, 15, 30, 60]
    const idx = presets.indexOf(activeMinutes.value)
    const next = presets[(idx + 1) % presets.length]
    setSleepMinutes(next)
    return next
  }

  const sleepLabel = computed(() => {
    if (remainingSeconds.value <= 0) return '⏰ 定时'
    const mins = Math.ceil(remainingSeconds.value / 60)
    return `⏰ ${mins}m`
  })

  return {
    remainingSeconds,
    activeMinutes,
    sleepLabel,
    setSleepMinutes,
    cycleSleepTimer,
    clearTimer
  }
}
