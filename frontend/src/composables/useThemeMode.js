import { computed, ref } from 'vue'

const STORAGE_KEY = 'readaria_theme_mode'
const stored = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null
const mode = ref(stored === 'light' || stored === 'dark' || stored === 'auto' ? stored : 'auto')

const mql = typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)') : null
const systemDark = ref(mql ? mql.matches : false)

const isDark = computed(() => (mode.value === 'auto' ? systemDark.value : mode.value === 'dark'))

function applyTheme() {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  if (isDark.value) {
    root.setAttribute('data-theme', 'dark')
    root.classList.add('van-theme-dark')
  } else {
    root.removeAttribute('data-theme')
    root.classList.remove('van-theme-dark')
  }
}

if (mql) {
  mql.addEventListener('change', (e) => {
    systemDark.value = e.matches
    applyTheme()
  })
}

applyTheme()

export function useThemeMode() {
  const cycleTheme = () => {
    const order = ['auto', 'dark', 'light']
    const next = order[(order.indexOf(mode.value) + 1) % order.length]
    mode.value = next
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(STORAGE_KEY, next)
    }
    applyTheme()
    return next
  }

  const themeLabel = computed(() => {
    if (mode.value === 'dark') return '🌙 夜间'
    if (mode.value === 'light') return '☀️ 日间'
    return isDark.value ? '🌙 自动' : '☀️ 自动'
  })

  return { mode, isDark, themeLabel, cycleTheme, applyTheme }
}
