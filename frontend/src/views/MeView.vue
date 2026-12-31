<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { showDialog, showToast, showLoadingToast, showConfirmDialog, closeToast } from 'vant'
import posthog from 'posthog-js'
import { initPostHog } from '@/utils/analytics'
import { useFeedStore } from '@/stores/feedStore'
import { useUserStore } from '@/stores/userStore'
import { usePwaStore } from '@/stores/pwaStore'
import { logout as logoutApi, deleteAccount, updateLanguage, updateAutoPodcast, updateTtsVoices } from '@/api/auth'
import { getTtsVoices } from '@/api/tts'
import { getLearningProfile, listVocab } from '@/api/learning'
import { getStudyStats } from '@/api/omlx'
import { listCachedAudios } from '@/utils/offlineAudioCache'
import VoicePicker from '@/components/VoicePicker.vue'
import { exportOpml, importOpml } from '@/api/feeds'
import { setLocale } from '@/i18n'
import request from '@/api/request'
import { frontendLogCollector } from '@/utils/frontendLogCollector'
import { useThemeMode } from '@/composables/useThemeMode'

const { t, locale } = useI18n({ useScope: 'global' })
const { mode: themeMode, setTheme } = useThemeMode()
const router = useRouter()
const feedStore = useFeedStore()
const userStore = useUserStore()
const pwaStore = usePwaStore()
const fileInput = ref(null)
const importing = ref(false)

const currentUser = computed(() => userStore.user)
const showDeleteConfirm = ref(false)
const deletePassword = ref('')
const aboutExpanded = ref(false)

// Feedback dialog
const showFeedback = ref(false)
const feedbackText = ref('')
const feedbackAttachLogs = ref(false)

// 个人学习与离线实时统计
const streakDays = ref(0)
const cefrLevel = ref('—')
const dueVocabCount = ref(0)
const offlineAudioCount = ref(0)

const quickEntries = computed(() => [
  {
    icon: '🌍',
    title: '每日精选',
    sub: '6 大中英主题',
    routeName: 'curated-daily'
  },
  {
    icon: '✨',
    title: '分级精读',
    sub: '语法与生词本',
    routeName: 'learning-hub'
  },
  {
    icon: '🔖',
    title: t('me.mySaved'),
    sub: '精选文章归档',
    routeName: 'saved'
  },
  {
    icon: '⚙️',
    title: t('me.manageFeeds'),
    sub: `${feedStore.feeds.length} 个订阅源`,
    routeName: 'feed-manage'
  }
])

async function loadProfileStats() {
  offlineAudioCount.value = listCachedAudios().length
  const [statsRes, profileRes, vocabRes] = await Promise.allSettled([
    getStudyStats(),
    getLearningProfile(),
    listVocab(true)
  ])
  if (statsRes.status === 'fulfilled') {
    const s = statsRes.value?.data || statsRes.value || {}
    streakDays.value = Number(s.streak_days || 0)
  }
  if (profileRes.status === 'fulfilled') {
    const p = profileRes.value?.data || profileRes.value || {}
    cefrLevel.value = p.reading_level || '未测评'
  }
  if (vocabRes.status === 'fulfilled') {
    const v = vocabRes.value?.data || vocabRes.value || {}
    const items = Array.isArray(v) ? v : (v.items || v.vocab || [])
    dueVocabCount.value = items.length
  }
}

onMounted(async () => {
  loadProfileStats()
  if (feedStore.feeds.length === 0) {
    try {
      await feedStore.fetchFeeds()
    } catch (error) {
      console.error('Failed to fetch feeds:', error)
    }
  }
})

// 响应式 consent 状态
const analyticsConsent = ref(localStorage.getItem('readaria_cookie_consent') === 'accepted')
const analyticsEnabled = computed(() => analyticsConsent.value)

let storageListener = null
let consentChangeListener = null
onMounted(() => {
  storageListener = (e) => {
    if (e.key === 'readaria_cookie_consent') {
      analyticsConsent.value = e.newValue === 'accepted'
    }
  }
  window.addEventListener('storage', storageListener)

  consentChangeListener = (e) => {
    if (e.detail?.consent) {
      analyticsConsent.value = e.detail.consent === 'accepted'
    }
  }
  window.addEventListener('readaria-consent-changed', consentChangeListener)
})
onUnmounted(() => {
  if (storageListener) {
    window.removeEventListener('storage', storageListener)
  }
  if (consentChangeListener) {
    window.removeEventListener('readaria-consent-changed', consentChangeListener)
  }
})

const toggleAnalytics = (enabled) => {
  if (enabled) {
    localStorage.setItem('readaria_cookie_consent', 'accepted')
    analyticsConsent.value = true
    window.dispatchEvent(new CustomEvent('readaria-consent-changed', { detail: { consent: 'accepted' } }))
    const posthogKey = import.meta.env.VITE_POSTHOG_KEY
    if (import.meta.env.PROD && posthogKey && !posthog.__loaded) {
      initPostHog(posthogKey)
    } else if (posthog.__loaded) {
      posthog.opt_in_capturing()
      try {
        if (userStore.isLoggedIn && userStore.user) {
          posthog.identify(userStore.user.id, {
            email: userStore.user.email,
            username: userStore.user.username,
          })
        }
      } catch (e) {}
    }
    showToast(t('common.success'))
  } else {
    localStorage.setItem('readaria_cookie_consent', 'declined')
    analyticsConsent.value = false
    window.dispatchEvent(new CustomEvent('readaria-consent-changed', { detail: { consent: 'declined' } }))
    if (posthog.__loaded) {
      posthog.opt_out_capturing()
      posthog.reset()
    }
    showToast(t('common.success'))
  }
}

const handleExportData = async () => {
  showLoadingToast({ message: t('me.dataExporting'), duration: 0, forbidClick: true })
  try {
    const res = await request({ url: '/api/auth/data-export', method: 'get', responseType: 'blob' })
    const data = res.data || res
    const blob = data instanceof Blob ? data : new Blob([typeof data === 'string' ? data : JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `readaria_data_export_${Date.now()}.json`
    a.click()
    URL.revokeObjectURL(url)
    closeToast()
    showToast({ message: t('me.dataExportSuccess'), icon: 'success' })
  } catch (error) {
    closeToast()
    showToast({ message: t('me.dataExportFailed'), icon: 'fail' })
  }
}

const isOAuthUser = computed(() => currentUser.value?.auth_provider === 'google')

const handleContactUs = () => {
  window.location.href = 'mailto:you@example.com'
}

const handleInstallApp = async () => {
  const result = await pwaStore.triggerInstall('me_view')
  if (result === 'manual-install') {
    showToast({ message: t('me.installAppManualHint'), duration: 4000 })
  } else if (result === 'unavailable') {
    showToast({ message: t('me.installAppUnavailable'), icon: 'fail' })
  }
}

const handleDeleteAccount = async () => {
  try {
    await showConfirmDialog({
      title: t('me.deleteAccount'),
      message: t('me.deleteAccountConfirm'),
      confirmButtonColor: '#ee0a24'
    })
  } catch {
    return
  }

  if (isOAuthUser.value) {
    await doDeleteAccount()
    return
  }

  deletePassword.value = ''
  showDeleteConfirm.value = true
}

const beforeDeleteClose = (action) => {
  if (action !== 'confirm') return true
  if (!deletePassword.value) {
    showToast({ message: t('me.deleteAccountPassword'), icon: 'fail' })
    return false
  }
  doDeleteAccount()
  return true
}

const doDeleteAccount = async () => {
  showLoadingToast({ message: t('common.loading'), duration: 0, forbidClick: true })
  try {
    await deleteAccount(deletePassword.value)
    closeToast()
    showToast({ message: t('me.deleteAccountSuccess'), icon: 'success' })
    await userStore.logout()
    setTimeout(() => router.replace({ name: 'login' }), 500)
  } catch (error) {
    closeToast()
    showToast({ message: t('me.deleteAccountFailed'), icon: 'fail' })
  }
}

const handleLogout = () => {
  showDialog({
    title: t('me.logoutConfirmTitle'),
    message: t('me.logoutConfirmMessage'),
  }).then(async () => {
    try {
      await logoutApi()
    } catch (error) {
      console.error('Logout API failed:', error)
    }

    await userStore.logout()

    showToast({
      message: t('me.logoutSuccess'),
      icon: 'success'
    })

    setTimeout(() => {
      router.replace({ name: 'login' })
    }, 500)
  }).catch(() => {})
}

// Language picker
const showLangPicker = ref(false)
const langActions = computed(() => [
  { name: '中文', value: 'zh', className: locale.value === 'zh' ? 'lang-active' : '' },
  { name: 'English', value: 'en', className: locale.value === 'en' ? 'lang-active' : '' },
])
const onLangSelect = async (action) => {
  setLocale(action.value)
  showLangPicker.value = false
  try {
    await updateLanguage(action.value)
    if (userStore.user) {
      userStore.user.preferred_language = action.value
    }
  } catch (e) {
    console.error('同步语言偏好失败', e)
  }
}

const onAutoPodcastChange = async (value) => {
  try {
    await updateAutoPodcast(value)
    if (userStore.user) {
      userStore.user.auto_podcast_enabled = value
      localStorage.setItem('readaria_user', JSON.stringify(userStore.user))
    }
  } catch (e) {
    console.error('同步自动播客设置失败', e)
    showToast({ message: t('common.updateFailed'), icon: 'fail' })
  }
}

// TTS 音色选择
const showVoicePicker = ref(false)
const voicePickerLang = ref('zh')
const voiceCatalog = ref({ zh: [], en: [] })
let voiceCatalogLoaded = false

const openVoicePicker = async (lang) => {
  voicePickerLang.value = lang
  showVoicePicker.value = true
  if (!voiceCatalogLoaded) {
    voiceCatalogLoaded = true
    try {
      voiceCatalog.value = await getTtsVoices()
    } catch (e) {
      voiceCatalogLoaded = false
      console.error('加载音色目录失败', e)
      showToast({ message: t('common.loadFailed'), icon: 'fail' })
    }
  }
}

const voiceCellLabel = (lang) => {
  const voiceId = lang === 'zh'
    ? currentUser.value?.tts_voice_zh
    : currentUser.value?.tts_voice_en
  if (!voiceId) return t('me.voiceDefault')
  const hit = (voiceCatalog.value[lang] || []).find(v => v.id === voiceId)
  if (hit) return hit.name
  const m = voiceId.match(/^[a-z]{2}-[A-Z]{2}-([A-Za-z]+)/)
  return m ? m[1] : voiceId
}

const onVoiceSelect = async (voiceId) => {
  const field = voicePickerLang.value === 'zh' ? 'tts_voice_zh' : 'tts_voice_en'
  try {
    await updateTtsVoices({ [field]: voiceId })
    if (userStore.user) {
      userStore.user[field] = voiceId
      localStorage.setItem('readaria_user', JSON.stringify(userStore.user))
    }
    showVoicePicker.value = false
    showToast({ message: t('common.success'), icon: 'success' })
  } catch (e) {
    console.error('保存音色偏好失败', e)
    showToast({ message: t('common.updateFailed'), icon: 'fail' })
  }
}

// Feedback
const openFeedback = () => {
  feedbackText.value = ''
  feedbackAttachLogs.value = false
  showFeedback.value = true
}

const submitFeedback = async () => {
  if (!feedbackText.value.trim()) return
  showLoadingToast({ message: t('common.loading'), duration: 0, forbidClick: true })
  try {
    const payload = {
      message: feedbackText.value,
      attach_logs: feedbackAttachLogs.value,
    }
    if (feedbackAttachLogs.value) {
      payload.frontend_logs = frontendLogCollector.logs || []
    }
    await request({
      url: '/api/v1/feedback',
      method: 'post',
      data: payload
    })
    closeToast()
    showFeedback.value = false
    showToast({ message: t('me.feedbackSent'), icon: 'success' })
  } catch {
    closeToast()
    showToast({ message: t('me.feedbackFailed'), icon: 'fail' })
  }
}

const handleExportOpml = async () => {
  showLoadingToast({ message: t('me.opmlExporting'), duration: 0, forbidClick: true })
  try {
    const res = await exportOpml()
    const blob = new Blob([res.data || res], { type: 'application/xml' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `readaria_feeds_${Date.now()}.opml`
    a.click()
    URL.revokeObjectURL(url)
    closeToast()
    showToast({ message: t('me.opmlExportSuccess'), icon: 'success' })
  } catch (error) {
    closeToast()
    showToast({ message: t('me.opmlExportFailed'), icon: 'fail' })
  }
}

const triggerImportOpml = () => {
  fileInput.value?.click()
}

const handleImportOpml = async (event) => {
  const file = event.target.files?.[0]
  if (!file) return

  event.target.value = ''

  if (!file.name.endsWith('.opml') && !file.name.endsWith('.xml')) {
    showToast({ message: t('me.opmlInvalidFile'), icon: 'fail' })
    return
  }

  importing.value = true
  showLoadingToast({ message: t('me.opmlImporting'), duration: 0, forbidClick: true })
  try {
    const res = await importOpml(file)
    const data = res.data || res
    closeToast()
    importing.value = false

    const msg = t('me.opmlImportResult', {
      imported: data.imported || 0,
      skipped: data.skipped || 0,
      failed: data.failed || 0
    })
    showDialog({ title: t('me.opmlImportDone'), message: msg })

    if (data.imported > 0) {
      await feedStore.fetchFeeds(true)
    }
  } catch (error) {
    closeToast()
    importing.value = false
    showToast({ message: t('me.opmlImportFailed'), icon: 'fail' })
  }
}
</script>

<template>
  <div class="me-view">
    <van-nav-bar :title="$t('me.title')" fixed placeholder />

    <main class="me-shell">
      <!-- 1. 顶部个人名片 + 实时学习状态条 -->
      <section class="profile-hero">
        <div class="profile-top">
          <div class="avatar">{{ currentUser?.username?.charAt(0).toUpperCase() || 'U' }}</div>
          <div class="user-info">
            <div class="username-row">
              <h1 class="username">{{ currentUser?.username || $t('me.notLoggedIn') }}</h1>
              <button
                type="button"
                class="cefr-pill"
                @click="router.push({ name: 'learning-hub' })"
              >
                {{ cefrLevel === '未测评' ? '等级测评 ›' : `CEFR ${cefrLevel}` }}
              </button>
            </div>
            <div class="email">{{ currentUser?.email || '' }}</div>
          </div>
        </div>

        <div class="stats-strip">
          <button type="button" class="stat-item" @click="router.push({ name: 'learning-hub' })">
            <strong>🔥 {{ streakDays }}<small>天</small></strong>
            <span>连续学习</span>
          </button>
          <button type="button" class="stat-item" @click="router.push({ name: 'learning-hub' })">
            <strong>{{ cefrLevel }}</strong>
            <span>阅读等级</span>
          </button>
          <button type="button" class="stat-item" @click="router.push({ name: 'learning-hub' })">
            <strong>{{ dueVocabCount }}</strong>
            <span>待复习词</span>
          </button>
          <button type="button" class="stat-item" @click="router.push({ name: 'listen' })">
            <strong>{{ offlineAudioCount }}</strong>
            <span>本地离线</span>
          </button>
        </div>
      </section>

      <!-- 2. 快捷功能宫格（移动端 2x2 / 平板桌面 4 列） -->
      <section class="quick-grid" aria-label="快捷入口">
        <button
          v-for="entry in quickEntries"
          :key="entry.routeName"
          type="button"
          class="quick-tile"
          @click="router.push({ name: entry.routeName })"
        >
          <span class="quick-icon">{{ entry.icon }}</span>
          <span class="quick-copy">
            <strong>{{ entry.title }}</strong>
            <small>{{ entry.sub }}</small>
          </span>
        </button>
      </section>

      <!-- 3. PWA 安装引导卡（未安装时显示） -->
      <div
        v-if="pwaStore.shouldShowInstallEntry"
        class="install-card"
        role="button"
        tabindex="0"
        :aria-label="$t('me.installApp')"
        @click="handleInstallApp"
        @keydown.enter.prevent="handleInstallApp"
        @keydown.space.prevent="handleInstallApp"
      >
        <div class="install-card-icon">
          <img src="/pwa-192x192.png" alt="Readaria" />
        </div>
        <div class="install-card-text">
          <div class="install-card-title">{{ $t('me.installApp') }}</div>
          <div class="install-card-subtitle">
            {{ (pwaStore.isIos && pwaStore.isSafari) ? $t('me.installAppDescIos') : $t('me.installAppDescAndroid') }}
          </div>
        </div>
        <van-icon name="arrow" class="install-card-arrow" />
      </div>

      <!-- 4. 外观与语音播报偏好 -->
      <section class="me-group">
        <p class="group-kicker">外观与语音播报</p>
        <div class="group-card">
          <div class="theme-row">
            <div class="theme-row-head">
              <strong>外观主题</strong>
              <span>暖纸日间 / 暖夜深色，支持跟随系统</span>
            </div>
            <div class="theme-segmented" role="radiogroup" aria-label="外观主题">
              <button
                type="button"
                class="theme-seg-btn"
                :class="{ active: themeMode === 'auto' }"
                @click="setTheme('auto')"
              >
                自动
              </button>
              <button
                type="button"
                class="theme-seg-btn"
                :class="{ active: themeMode === 'light' }"
                @click="setTheme('light')"
              >
                ☀️ 日间
              </button>
              <button
                type="button"
                class="theme-seg-btn"
                :class="{ active: themeMode === 'dark' }"
                @click="setTheme('dark')"
              >
                🌙 夜间
              </button>
            </div>
          </div>
          <van-cell
            :title="$t('me.language')"
            :value="locale === 'en' ? 'English' : '中文'"
            is-link
            @click="showLangPicker = true"
          />
          <van-cell
            :title="$t('me.ttsVoiceZh')"
            :value="voiceCellLabel('zh')"
            is-link
            @click="openVoicePicker('zh')"
          />
          <van-cell
            :title="$t('me.ttsVoiceEn')"
            :value="voiceCellLabel('en')"
            is-link
            @click="openVoicePicker('en')"
          />
          <van-cell :title="$t('me.autoPodcast')" :border="false">
            <template #right-icon>
              <van-switch
                :model-value="currentUser?.auto_podcast_enabled ?? true"
                @update:model-value="onAutoPodcastChange"
                size="20px"
              />
            </template>
          </van-cell>
        </div>
      </section>

      <!-- 5. 订阅数据与反馈 -->
      <section class="me-group">
        <p class="group-kicker">订阅数据与反馈</p>
        <div class="group-card">
          <van-cell :title="$t('me.opmlImport')" is-link @click="triggerImportOpml" />
          <van-cell :title="$t('me.opmlExport')" is-link @click="handleExportOpml" />
          <input ref="fileInput" type="file" accept=".opml,.xml" style="display:none" @change="handleImportOpml" />
          <van-cell :title="$t('me.analytics')" :label="$t('me.analyticsDesc')">
            <template #right-icon>
              <van-switch
                :model-value="analyticsEnabled"
                @update:model-value="toggleAnalytics"
                size="20px"
              />
            </template>
          </van-cell>
          <van-cell
            :title="$t('me.feedback')"
            :label="$t('me.feedbackDesc')"
            :border="false"
            is-link
            @click="openFeedback"
          />
        </div>
      </section>

      <!-- 6. 关于与隐私（统一圆角卡片 + 原生折叠，杜绝 van-collapse 方角发丝线） -->
      <section class="me-group">
        <p class="group-kicker">关于与账号</p>
        <div class="group-card">
          <button
            type="button"
            class="about-toggle-btn"
            :aria-expanded="aboutExpanded"
            @click="aboutExpanded = !aboutExpanded"
          >
            <span>{{ $t('me.about') }}</span>
            <van-icon :name="aboutExpanded ? 'arrow-up' : 'arrow-down'" class="about-toggle-icon" />
          </button>
          <div v-if="aboutExpanded" class="about-expanded-list">
            <van-cell :title="$t('me.dataExport')" is-link @click="handleExportData" />
            <van-cell :title="$t('me.privacyPolicy')" is-link @click="router.push({ name: 'privacy' })" />
            <van-cell :title="$t('me.termsOfService')" is-link @click="router.push({ name: 'terms' })" />
            <van-cell :title="$t('me.contactUs')" is-link @click="handleContactUs" />
            <van-cell
              :title="$t('me.deleteAccount')"
              title-class="danger-text"
              :border="false"
              is-link
              @click="handleDeleteAccount"
            />
          </div>
        </div>
      </section>

      <!-- 7. 退出登录（统一卡片圆角与柔和危险态） -->
      <div class="logout-section">
        <button type="button" class="logout-btn" @click="handleLogout">
          {{ $t('me.logout') }}
        </button>
      </div>
    </main>

    <!-- Language picker -->
    <van-action-sheet
      v-model:show="showLangPicker"
      :actions="langActions"
      :cancel-text="$t('common.cancel')"
      safe-area-inset-bottom
      teleport="body"
      @select="onLangSelect"
    />

    <!-- TTS voice picker -->
    <VoicePicker
      v-model:show="showVoicePicker"
      :title="voicePickerLang === 'zh' ? $t('me.voicePickerZh') : $t('me.voicePickerEn')"
      :lang="voicePickerLang"
      :voices="voiceCatalog[voicePickerLang] || []"
      :model-value="voicePickerLang === 'zh' ? (currentUser?.tts_voice_zh ?? null) : (currentUser?.tts_voice_en ?? null)"
      @select="onVoiceSelect"
    />

    <!-- Feedback dialog -->
    <van-dialog
      v-model:show="showFeedback"
      :title="$t('me.feedback')"
      show-cancel-button
      :before-close="(action) => { if (action === 'confirm') { submitFeedback(); return false } return true }"
    >
      <div style="padding: 16px">
        <van-field
          v-model="feedbackText"
          type="textarea"
          :placeholder="$t('me.feedbackPlaceholder')"
          rows="4"
          autosize
        />
        <van-checkbox v-model="feedbackAttachLogs" style="margin-top: 8px">
          {{ $t('me.feedbackAttachLogs') }}
        </van-checkbox>
      </div>
    </van-dialog>

    <!-- Delete account password confirmation dialog -->
    <van-dialog
      v-model:show="showDeleteConfirm"
      :title="t('me.deleteAccount')"
      show-cancel-button
      :confirm-button-color="'#ee0a24'"
      :before-close="beforeDeleteClose"
    >
      <div style="padding: 16px">
        <van-field
          v-model="deletePassword"
          type="password"
          :placeholder="t('me.deleteAccountPassword')"
        />
      </div>
    </van-dialog>
  </div>
</template>

<style scoped>
.me-view {
  min-height: 100vh;
  min-height: 100dvh;
  background:
    radial-gradient(circle at top right, rgba(199, 91, 57, 0.11), transparent 28%),
    linear-gradient(180deg, var(--readaria-paper) 0%, var(--readaria-stone) 100%);
  padding-bottom: calc(132px + env(safe-area-inset-bottom, 0px));
}

.me-shell {
  padding: 14px 12px 24px;
  display: grid;
  gap: 14px;
}

/* 1. Profile Hero + Stats Strip */
.profile-hero {
  border-radius: 24px;
  border: 1px solid var(--readaria-border);
  background: linear-gradient(155deg, var(--readaria-accent-soft) 0%, var(--readaria-surface) 58%);
  box-shadow: var(--readaria-card-shadow);
  padding: 18px;
  display: grid;
  gap: 16px;
}

.profile-top {
  display: flex;
  align-items: center;
  gap: 14px;
}

.avatar {
  width: 58px;
  height: 58px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--readaria-accent) 0%, #9a674f 100%);
  color: #fff8f0;
  display: grid;
  place-items: center;
  font-family: var(--readaria-serif);
  font-size: 24px;
  font-weight: 700;
  flex-shrink: 0;
  box-shadow: 0 8px 18px rgba(199, 91, 57, 0.24);
}

.user-info {
  flex: 1;
  min-width: 0;
}

.username-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.username {
  margin: 0;
  font-family: var(--readaria-serif);
  font-size: 20px;
  font-weight: 700;
  color: var(--readaria-ink);
  line-height: 1.25;
}

.cefr-pill {
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-accent);
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}

.email {
  margin-top: 3px;
  font-size: 13px;
  color: var(--readaria-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stats-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  padding-top: 12px;
  border-top: 1px solid var(--readaria-border);
}

.stat-item {
  border: none;
  background: var(--readaria-elevated);
  border-radius: 14px;
  padding: 10px 4px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  cursor: pointer;
  transition: transform 0.12s ease;
}

.stat-item:active {
  transform: scale(0.96);
}

.stat-item strong {
  font-size: 15px;
  font-weight: 700;
  color: var(--readaria-ink);
  line-height: 1.2;
}

.stat-item strong small {
  font-size: 11px;
  font-weight: 600;
  margin-left: 1px;
}

.stat-item span {
  font-size: 11px;
  color: var(--readaria-muted);
}

/* 2. Quick Entry Grid */
.quick-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.quick-tile {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 13px 12px;
  border-radius: 20px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-surface);
  box-shadow: var(--readaria-card-shadow);
  text-align: left;
  cursor: pointer;
  transition: transform 0.12s ease, border-color 0.15s ease;
}

.quick-tile:active {
  transform: scale(0.97);
  border-color: var(--readaria-accent);
}

.quick-icon {
  width: 38px;
  height: 38px;
  border-radius: 12px;
  background: var(--readaria-accent-soft);
  display: grid;
  place-items: center;
  font-size: 18px;
  flex-shrink: 0;
}

.quick-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.quick-copy strong {
  font-size: 14px;
  font-weight: 700;
  color: var(--readaria-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.quick-copy small {
  font-size: 11px;
  color: var(--readaria-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 3. PWA install entry card */
.install-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  border-radius: 22px;
  background: linear-gradient(135deg, #1b293a 0%, #1e3a5f 100%);
  color: white;
  box-shadow: 0 14px 30px rgba(23, 33, 48, 0.18);
  cursor: pointer;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}

.install-card:active {
  transform: scale(0.985);
}

.install-card-icon {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  overflow: hidden;
  flex-shrink: 0;
  background: rgba(255, 255, 255, 0.08);
}

.install-card-icon img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.install-card-text {
  flex: 1;
  min-width: 0;
}

.install-card-title {
  font-size: 15px;
  font-weight: 600;
  line-height: 1.3;
  margin-bottom: 3px;
}

.install-card-subtitle {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.78);
  line-height: 1.4;
}

.install-card-arrow {
  color: rgba(255, 255, 255, 0.72);
  font-size: 16px;
  flex-shrink: 0;
}

/* 4. Grouped Settings Cards */
.me-group {
  display: grid;
  gap: 8px;
}

.group-kicker {
  margin: 0;
  padding-left: 8px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--readaria-muted);
}

.group-card {
  overflow: hidden;
  border-radius: 22px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-surface);
  box-shadow: var(--readaria-card-shadow);
  isolation: isolate;
}

.theme-row {
  padding: 14px 16px;
  display: grid;
  gap: 10px;
  border-bottom: 1px solid var(--readaria-border);
}

.theme-row-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.theme-row-head strong {
  font-size: 14px;
  font-weight: 500;
  color: var(--readaria-ink);
}

.theme-row-head span {
  font-size: 12px;
  color: var(--readaria-muted);
}

.about-toggle-btn {
  width: 100%;
  min-height: 50px;
  padding: 13px 16px;
  border: none;
  background: transparent;
  color: var(--readaria-ink);
  font-size: 14px;
  font-weight: 500;
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
}

.about-toggle-btn:active {
  background: var(--readaria-elevated);
}

.about-toggle-icon {
  color: var(--readaria-muted);
  font-size: 14px;
}

.about-expanded-list {
  border-top: 1px solid var(--readaria-border);
}

:deep(.van-cell) {
  background: var(--readaria-surface);
  color: var(--readaria-ink);
}

:deep(.van-cell::after) {
  border-bottom-color: var(--readaria-border);
}

:deep(.lang-active) {
  color: var(--readaria-accent) !important;
  font-weight: 600;
}

.danger-text {
  color: #e0483a !important;
}

.theme-segmented {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 3px;
  padding: 3px;
  border-radius: 14px;
  background: var(--readaria-stone);
  border: 1px solid var(--readaria-border);
}

.theme-seg-btn {
  height: 34px;
  border: none;
  border-radius: 11px;
  padding: 0 6px;
  font-size: 12px;
  font-weight: 600;
  background: transparent;
  color: var(--readaria-muted);
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s ease, color 0.15s ease, box-shadow 0.15s ease;
}

.theme-seg-btn.active {
  background: var(--readaria-surface);
  color: var(--readaria-ink);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
}

.logout-section {
  padding: 4px 0 8px;
}

.logout-btn {
  width: 100%;
  min-height: 48px;
  border-radius: 22px;
  border: 1px solid rgba(224, 72, 58, 0.34);
  background: var(--readaria-surface);
  color: #e0483a;
  font-size: 15px;
  font-weight: 600;
  box-shadow: var(--readaria-card-shadow);
  cursor: pointer;
  transition: transform 0.12s ease, background 0.15s ease;
}

.logout-btn:active {
  transform: scale(0.985);
  background: rgba(224, 72, 58, 0.08);
}

@media (min-width: 640px) {
  .quick-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

@media (min-width: 768px) {
  .me-shell {
    max-width: 760px;
    margin: 0 auto;
    padding: 22px 24px 36px;
  }
}
</style>
