import { ref } from 'vue'

const TABLET_MIN_WIDTH = 640
const DESKTOP_MIN_WIDTH = 1024
const WIDE_MIN_WIDTH = 1280

// 模块级单例：SPA 生命周期内常驻，无需解绑
const mqlTablet = window.matchMedia(`(min-width: ${TABLET_MIN_WIDTH}px) and (max-width: ${DESKTOP_MIN_WIDTH - 1}px)`)
const mqlDesktop = window.matchMedia(`(min-width: ${DESKTOP_MIN_WIDTH}px)`)
const mqlWide = window.matchMedia(`(min-width: ${WIDE_MIN_WIDTH}px)`)

const isTablet = ref(mqlTablet.matches)
const isDesktop = ref(mqlDesktop.matches)
const isWide = ref(mqlWide.matches)
const isMobile = ref(!mqlTablet.matches && !mqlDesktop.matches)

const syncFlags = () => {
  isTablet.value = mqlTablet.matches
  isDesktop.value = mqlDesktop.matches
  isWide.value = mqlWide.matches
  isMobile.value = !mqlTablet.matches && !mqlDesktop.matches
}

mqlTablet.addEventListener('change', syncFlags)
mqlDesktop.addEventListener('change', syncFlags)
mqlWide.addEventListener('change', syncFlags)

export function useBreakpoint() {
  return { isMobile, isTablet, isDesktop, isWide }
}
