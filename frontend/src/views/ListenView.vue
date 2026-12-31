<script setup>
defineOptions({ name: 'ListenView' })
import { computed, ref, onMounted, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { showToast, showConfirmDialog } from 'vant'
import { useQueueStore } from '@/stores/queueStore'
import { usePodcastStore } from '@/stores/podcastStore'
import { usePlayerStore } from '@/stores/playerStore'
import { useDialoguePlayerStore } from '@/stores/dialoguePlayerStore'
import { useFeedStore } from '@/stores/feedStore'
import { resolveSourceName } from '@/utils/sourceName'
import { getDailyCuratedArticles } from '@/api/learning'
import { getMorningBriefing, generateMorningBriefing, recordStudyActivity } from '@/api/omlx'
import { activateAudioSource } from '@/composables/useAudioCoordinator'
import { listCachedAudios, removeCachedAudio } from '@/utils/offlineAudioCache'

const { t } = useI18n()
const router = useRouter()
const route = useRoute()
const queueStore = useQueueStore()
const podcastStore = usePodcastStore()
const playerStore = usePlayerStore()
const dialogueStore = useDialoguePlayerStore()
const feedStore = useFeedStore()

const podcastLoading = ref(false)
const generating = ref(false)
const refreshing = ref(false)
const podcastSectionRef = ref(null)

// 🌅 今日 5 分钟双人早报（C 位秒播）
const morningLang = ref(localStorage.getItem('readaria_morning_lang') || 'zh')
const morningBriefing = ref(null)
const morningLoading = ref(false)

// 📻 一键连播电台（6 主题直连）
const radioStations = [
  { id: 'china', icon: '🇨🇳', title: '中文精选', sub: '少数派 · 阮一峰 · 36氪' },
  { id: 'tech', icon: '💻', title: '科技前沿', sub: 'Ars · Verge · TC' },
  { id: 'finance', icon: '📈', title: '全球财经', sub: 'CNBC · Yahoo · Investing' },
  { id: 'sports', icon: '⚽', title: '体育热点', sub: 'Sky · CBS Sports' },
  { id: 'lifestyle', icon: '🌿', title: '数字生活', sub: 'Lifehacker · NPR' },
  { id: 'travel', icon: '✈️', title: '旅行探索', sub: 'Nomadic · Traveler' }
]
const curatedByTopic = ref({})
const startingStationId = ref(null)

// 📥 本地离线缓存清单
const offlineItems = ref([])

function refreshOfflineList() {
  offlineItems.value = listCachedAudios()
}

async function loadMorningBriefing() {
  try {
    const res = await getMorningBriefing(null, morningLang.value)
    const data = res?.data || res
    morningBriefing.value = data?.ready && data?.briefing ? data.briefing : null
  } catch {
    morningBriefing.value = null
  }
}

async function loadCuratedRadio() {
  try {
    const res = await getDailyCuratedArticles()
    const data = res?.data || res
    curatedByTopic.value = data?.articles_by_topic || {}
  } catch {}
}

onMounted(async () => {
  refreshOfflineList()
  podcastLoading.value = true
  try {
    await Promise.all([
      podcastStore.fetchPodcasts().catch(() => {}),
      loadMorningBriefing(),
      loadCuratedRadio(),
      feedStore.feeds.length === 0 ? feedStore.fetchFeeds().catch(() => {}) : Promise.resolve()
    ])
  } finally {
    podcastLoading.value = false
  }

  if (route.query.scrollTo === 'podcast') {
    nextTick(() => {
      podcastSectionRef.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      router.replace({ query: {} })
    })
  }
})

async function toggleMorningLang() {
  morningLang.value = morningLang.value === 'zh' ? 'en' : 'zh'
  localStorage.setItem('readaria_morning_lang', morningLang.value)
  morningBriefing.value = null
  await loadMorningBriefing()
}

async function handlePlayMorningBriefing() {
  dialogueStore.primeAudioGesture()
  activateAudioSource('dialogue')
  if (morningBriefing.value) {
    recordStudyActivity('listen', 1).catch(() => {})
    await dialogueStore.startDialogue(morningBriefing.value, true)
    refreshOfflineList()
    return
  }
  morningLoading.value = true
  dialogueStore.isPreparingScript = true
  dialogueStore.isSheetOpen = true
  try {
    const res = await generateMorningBriefing(null, morningLang.value)
    const data = res?.data || res
    dialogueStore.isPreparingScript = false
    if (data?.briefing) {
      morningBriefing.value = data.briefing
      recordStudyActivity('listen', 1).catch(() => {})
      await dialogueStore.startDialogue(data.briefing, true)
      refreshOfflineList()
    }
  } catch (err) {
    dialogueStore.isPreparingScript = false
    dialogueStore.isSheetOpen = false
    showToast(err?.response?.data?.detail || '每日早报生成失败，请稍后重试')
  } finally {
    morningLoading.value = false
  }
}

async function playRadioStation(station) {
  if (startingStationId.value) return
  startingStationId.value = station.id
  try {
    let list = curatedByTopic.value[station.id] || []
    if (!list.length) {
      const res = await getDailyCuratedArticles({ topic: station.id })
      const data = res?.data || res
      list = data?.articles_by_topic?.[station.id] || []
      if (list.length) curatedByTopic.value[station.id] = list
    }
    if (!list.length) {
      showToast(`${station.title} 今日精选准备中，前往精选页刷新`)
      router.push({ name: 'curated-daily' })
      return
    }
    activateAudioSource('article')
    playerStore.setPlayMode('sequential')
    const normalized = list.map((a) => ({
      id: a.id,
      title: a.title,
      url: a.url,
      summary: a.summary || '',
      content: a.content || a.summary || '',
      source: a.source || station.title,
      published_at: a.published_at
    }))
    recordStudyActivity('listen', 1).catch(() => {})
    await playerStore.playFromList(normalized, 0)
    router.push({ name: 'player' })
  } catch {
    showToast('启动连播失败，请稍后重试')
  } finally {
    startingStationId.value = null
  }
}

async function playOfflineItem(item) {
  dialogueStore.primeAudioGesture()
  activateAudioSource('dialogue')
  await dialogueStore.startDialogue({
    cache_key: item.key,
    podcast_title: item.title,
    audio_url: `/api/v1/omlx/dialogue-audio/${item.key}`,
    turns: []
  }, false)
  showToast(`正在离线播放：${item.title}`)
}

async function deleteOfflineItem(key) {
  await removeCachedAudio(key)
  refreshOfflineList()
  showToast('已删除本地离线缓存')
}

// ===== 冷启动恢复继续收听（仅在底部悬浮播放条尚未显示时出现，避免同屏双入口） =====
const isFloatingBarActive = computed(() =>
  Boolean(
    dialogueStore.isActive ||
    playerStore.isPlaying ||
    playerStore.isPaused ||
    playerStore.isLoadingAudio ||
    playerStore.isActivatingFallback
  )
)
const showColdResumeBanner = computed(() => Boolean(playerStore.currentArticle) && !isFloatingBarActive.value)
const showPersonalRssPodcasts = computed(() => feedStore.feeds.length > 0 || podcastStore.podcasts.length > 0)

const activeSessionTitle = computed(() => playerStore.currentArticle?.title || '')
const activeSessionSub = computed(() =>
  t('listen.elapsedLabel', { time: formatDuration(Math.floor(playerStore.currentTime)) })
)

const resumeActiveSession = async () => {
  if (dialogueStore.isActive && dialogueStore.activeDialogue) {
    dialogueStore.isSheetOpen = true
    if (!dialogueStore.isPlaying) dialogueStore.resume()
    return
  }
  if (playerStore.currentArticle && !playerStore.isPlaying && !playerStore.isPaused) {
    await playerStore.playArticle(playerStore.currentArticle)
    if (!playerStore.isPlaying && !playerStore.isPaused && !playerStore.isLoadingAudio) {
      showToast(t('player.resumeFailed'))
      return
    }
  } else if (playerStore.isPaused) {
    playerStore.togglePlayPause()
  }
  router.push({ name: 'player' })
}

const queueMinutes = computed(() => Math.max(1, queueStore.length * 5))
const latestPodcast = computed(() => podcastStore.latestPodcast)
const todayPodcast = computed(() => podcastStore.todayPodcast)
const podcastActionDisabled = computed(() => generating.value || podcastStore.isTodayPodcastInProgress)
const podcastActionLoading = computed(() => generating.value || podcastStore.isTodayPodcastInProgress)
const podcastActionLabel = computed(() => {
  if (podcastStore.isTodayPodcastCompleted) return t('podcast.listenToday')
  if (podcastStore.isTodayPodcastInProgress) return t('podcast.generatingToday')
  if (podcastStore.todayPodcastStatus === 'failed') return t('podcast.retryGenerate')
  return latestPodcast.value ? t('podcast.generate') : t('podcast.generateFirst')
})

const playAll = () => queueStore.playAll()

const openArticle = (article) => {
  if (!article?.url) return
  try {
    sessionStorage.setItem(`article_${encodeURIComponent(article.url)}`, JSON.stringify(article))
  } catch (_) {}
  router.push({
    name: 'article-detail',
    params: { id: encodeURIComponent(article.url) },
    state: {
      article: {
        id: article.id,
        title: article.title,
        url: article.url,
        author: article.author,
        published_at: article.published_at,
        summary: article.summary,
        content: article.content,
        source: article.source
      }
    }
  })
}

const onQueuePlayButton = (article, index) => {
  if (isQueueItemPlaying(article)) {
    playerStore.togglePlayPause()
    return
  }
  playerStore.playFromList([...queueStore.queue], index)
}

const removeQueueItem = (index) => queueStore.removeFromQueue(index)

const clearQueue = async () => {
  try {
    await showConfirmDialog({
      title: t('common.hint'),
      message: t('listen.clearQueueConfirm')
    })
    queueStore.clearQueue()
    showToast(t('common.cleared'))
  } catch (_) {}
}

const isQueueItemPlaying = (article) => {
  if (!playerStore.currentArticle) return false
  return playerStore.currentArticle.url === article.url
}

const onGenerate = async () => {
  if (generating.value) return
  generating.value = true
  try {
    const result = await podcastStore.generatePodcast()
    if (result.status === 'completed') showToast(t('podcast.alreadyGenerated'))
    else if (result.status === 'pending' || result.status === 'generating') showToast(t('podcast.generateInProgress'))
    else showToast(t('podcast.generateStarted'))
  } catch (error) {
    const detail = error.response?.data?.detail
    showToast((typeof detail === 'string' ? detail : null) || error.response?.data?.message || t('podcast.generateFailed'))
  } finally {
    generating.value = false
  }
}

const onPodcastAction = () => {
  if (podcastStore.isTodayPodcastCompleted && todayPodcast.value) viewPodcast(todayPodcast.value, true)
  else if (podcastStore.isTodayPodcastInProgress) showToast(t('podcast.generateInProgress'))
  else onGenerate()
}

const viewPodcast = (podcast, autoPlay = false) => {
  if (podcast.generation_status === 'completed') {
    router.push({ name: 'podcast-detail', params: { id: podcast.id }, state: { autoPlay } })
  } else {
    showToast(t('podcast.statusToast', { status: getStatusText(podcast.generation_status) }))
  }
}

const getStatusText = (status) => ({
  pending: t('podcast.pending'),
  generating: t('podcast.processing'),
  completed: t('podcast.completed'),
  failed: t('podcast.failed')
}[status] || status)

const formatDuration = (seconds) => {
  if (!seconds) return '0:00'
  const minutes = Math.floor(seconds / 60)
  const secs = seconds % 60
  return `${minutes}:${secs.toString().padStart(2, '0')}`
}

const formatDate = (dateString) => {
  if (!dateString) return t('common.unknown')
  const date = new Date(dateString)
  const diff = Date.now() - date.getTime()
  const days = Math.floor(diff / 86400000)
  if (days === 0) return t('common.today')
  if (days === 1) return t('common.yesterday')
  if (days < 7) return t('common.daysAgo', { n: days })
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

const getSourceName = (sourceUrl) => (sourceUrl ? resolveSourceName(feedStore.feeds, sourceUrl) || '' : '')

const onRefresh = async () => {
  refreshing.value = true
  try {
    refreshOfflineList()
    await Promise.all([
      podcastStore.fetchPodcasts().catch(() => {}),
      loadMorningBriefing(),
      loadCuratedRadio()
    ])
    showToast(t('common.refreshSuccess'))
  } finally {
    refreshing.value = false
  }
}
</script>

<template>
  <div class="listen-view">
    <van-nav-bar :title="$t('nav.listen')" fixed placeholder />

    <van-pull-refresh v-model="refreshing" @refresh="onRefresh">
      <main class="listen-content">
        <!-- 1. 冷启动继续收听条（仅在未显示底部悬浮条时出现，避免同屏双播放入口） -->
        <section v-if="showColdResumeBanner" class="resume-banner" @click="resumeActiveSession">
          <div class="resume-dot">▶</div>
          <div class="resume-info">
            <span class="resume-kicker">继续收听</span>
            <strong class="resume-title">{{ activeSessionTitle }}</strong>
            <small class="resume-sub">{{ activeSessionSub }}</small>
          </div>
          <van-icon name="arrow" class="resume-arrow" />
        </section>

        <!-- 2. C 位主角：今日 5 分钟双人早报（中/英一键切换 + 1 秒开播） -->
        <section class="listen-hero morning-card">
          <div class="morning-top-row">
            <p class="section-kicker" style="margin:0;">🌅 今日 5 分钟双人早报</p>
            <button
              type="button"
              class="lang-pill"
              :disabled="morningLoading"
              @click="toggleMorningLang"
            >
              {{ morningLang === 'zh' ? '🇨🇳 中文版 · 切英文' : '🇺🇸 英文版 · 切中文' }}
            </button>
          </div>
          <h1>
            {{ morningBriefing?.podcast_title || (morningLang === 'zh' ? 'Jack & Rose 中文 5 分钟速览今日热点' : 'Jack & Rose 5-Min Global Morning Briefing') }}
          </h1>
          <p>
            {{ morningBriefing ? '已预生成就绪 · 点击即刻免手连听，支持逐句高亮、追问与本地离线缓存' : '串联中文精选与全球 5 大外刊头条，通勤闭眼听完今天最重要的事' }}
          </p>
          <div class="hero-actions">
            <van-button
              round
              type="primary"
              :loading="morningLoading"
              :disabled="morningLoading"
              @click="handlePlayMorningBriefing"
            >
              {{ morningBriefing ? '▶ 立即秒播早报' : '✨ 生成并播放早报' }}
            </van-button>
            <van-button round plain class="soft-button" @click="router.push({ name: 'curated-daily' })">
              浏览全部精选
            </van-button>
          </div>
        </section>

        <!-- 3. 场景化一键连播电台（6 主题直连，点一下连听 10 篇） -->
        <section class="listen-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">📻 一键连播电台</p>
              <h2>通勤随身听 · 点即连播</h2>
            </div>
            <button type="button" class="text-link-btn" @click="router.push({ name: 'curated-daily' })">
              全部精选 ›
            </button>
          </div>
          <div class="radio-grid">
            <button
              v-for="st in radioStations"
              :key="st.id"
              type="button"
              class="radio-tile"
              :disabled="startingStationId === st.id"
              @click="playRadioStation(st)"
            >
              <span class="radio-icon">
                <van-loading v-if="startingStationId === st.id" size="16" color="var(--readaria-accent)" />
                <template v-else>{{ st.icon }}</template>
              </span>
              <span class="radio-copy">
                <strong>{{ st.title }}</strong>
                <small>{{ (curatedByTopic[st.id]?.length ? `${curatedByTopic[st.id].length} 篇连播` : st.sub) }}</small>
              </span>
            </button>
          </div>
        </section>

        <!-- 4. 我的待听队列（空队列自动折叠为单行轻量提示，不占满半屏） -->
        <section class="listen-card" :class="{ 'listen-card--compact': queueStore.isEmpty }">
          <div class="card-head">
            <div>
              <p class="section-kicker">{{ $t('listen.yourQueue') }}</p>
              <h2 v-if="!queueStore.isEmpty">{{ $t('listen.queueSummary', { count: queueStore.length, minutes: queueMinutes }) }}</h2>
              <p v-else class="compact-empty-hint">待听队列为空 · 阅读文章时可随时「加入队列」</p>
            </div>
            <van-button v-if="!queueStore.isEmpty" size="small" round type="primary" @click="playAll">
              {{ $t('listen.playAll') }}
            </van-button>
            <button v-else type="button" class="text-link-btn" @click="router.push({ name: 'feed' })">
              去逛订阅 ›
            </button>
          </div>

          <div v-if="!queueStore.isEmpty" class="queue-list">
            <van-swipe-cell v-for="(article, index) in queueStore.queue" :key="article.url">
              <div
                class="queue-item"
                :class="{ playing: isQueueItemPlaying(article) }"
                @click="openArticle(article)"
              >
                <span class="queue-index">{{ index + 1 }}</span>
                <div class="queue-body">
                  <strong>{{ article.title }}</strong>
                  <span v-if="getSourceName(article.source)">{{ getSourceName(article.source) }}</span>
                </div>
                <button
                  class="queue-play-btn"
                  :aria-label="$t('listen.playFromHere')"
                  @click.stop="onQueuePlayButton(article, index)"
                >
                  <van-icon
                    :name="isQueueItemPlaying(article) && playerStore.isPlaying ? 'pause' : 'play'"
                    size="18"
                  />
                </button>
              </div>
              <template #right>
                <van-button square type="danger" class="queue-delete-btn" @click="removeQueueItem(index)">
                  {{ $t('common.delete') }}
                </van-button>
              </template>
            </van-swipe-cell>
            <button class="clear-button" @click="clearQueue">{{ $t('listen.clearQueue') }}</button>
          </div>
        </section>

        <!-- 5. 本地离线音频库（地铁 / 弱网免流量秒播） -->
        <section v-if="offlineItems.length > 0" class="listen-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">📥 本地离线缓存</p>
              <h2>已离线 {{ offlineItems.length }} 档节目 · 断网可听</h2>
            </div>
          </div>
          <div class="earlier-list">
            <div
              v-for="item in offlineItems"
              :key="item.key"
              class="earlier-item"
              @click="playOfflineItem(item)"
            >
              <strong class="offline-title">▶ {{ item.title }}</strong>
              <button type="button" class="offline-del-btn" @click.stop="deleteOfflineItem(item.key)">移除</button>
            </div>
          </div>
        </section>

        <!-- 6. 个人 RSS 订阅播客（仅当用户有 RSS 订阅或往期播客时展示，降级为次级卡片不与早报打架） -->
        <section v-if="showPersonalRssPodcasts" ref="podcastSectionRef" class="listen-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">我的 RSS 订阅播客</p>
              <h2>按个人订阅源生成的每日回顾</h2>
            </div>
          </div>

          <div v-if="latestPodcast" class="podcast-highlight" @click="viewPodcast(latestPodcast)">
            <div class="podcast-mark">▶</div>
            <div>
              <strong>{{ latestPodcast.title }}</strong>
              <p>
                {{ getStatusText(latestPodcast.generation_status) }}
                <span v-if="latestPodcast.duration"> · {{ formatDuration(latestPodcast.duration) }}</span>
                · {{ formatDate(latestPodcast.created_at) }}
              </p>
            </div>
          </div>

          <div v-else class="empty-state">
            <p>{{ $t('podcast.empty') }}</p>
          </div>

          <van-button
            round
            type="primary"
            :loading="podcastActionLoading"
            :disabled="podcastActionDisabled"
            :loading-text="$t('podcast.generatingToday')"
            @click="onPodcastAction"
          >
            {{ podcastActionLabel }}
          </van-button>
        </section>

        <section v-if="podcastStore.podcasts.length > 1" class="listen-card">
          <p class="section-kicker">{{ $t('listen.earlier') }}</p>
          <div class="earlier-list">
            <div
              v-for="podcast in podcastStore.podcasts.slice(1, 4)"
              :key="podcast.id"
              class="earlier-item"
              @click="viewPodcast(podcast)"
            >
              <strong>{{ podcast.title }}</strong>
              <span>{{ formatDate(podcast.created_at) }}</span>
            </div>
          </div>
        </section>

        <van-loading v-if="podcastLoading && podcastStore.podcasts.length === 0" class="loading" type="spinner">
          {{ $t('common.loading') }}
        </van-loading>
      </main>
    </van-pull-refresh>
  </div>
</template>

<style scoped>
.listen-view {
  min-height: 100vh;
  min-height: 100dvh;
  background:
    radial-gradient(circle at top right, rgba(199, 91, 57, 0.12), transparent 28%),
    linear-gradient(180deg, var(--readaria-paper) 0%, var(--readaria-stone) 100%);
  padding-bottom: calc(132px + env(safe-area-inset-bottom, 0px));
}

.listen-content {
  padding: 14px 12px 24px;
  display: grid;
  gap: 14px;
}

.resume-banner {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 20px;
  background: var(--readaria-surface);
  border: 1px solid var(--readaria-accent);
  box-shadow: var(--readaria-card-shadow);
  cursor: pointer;
}

.resume-dot {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  background: var(--readaria-cta-bg);
  color: var(--readaria-cta-fg);
  display: grid;
  place-items: center;
  font-size: 14px;
  flex-shrink: 0;
}

.resume-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.resume-kicker {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--readaria-accent);
}

.resume-title {
  font-size: 14px;
  color: var(--readaria-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.resume-sub {
  font-size: 12px;
  color: var(--readaria-muted);
}

.resume-arrow {
  color: var(--readaria-muted);
  flex-shrink: 0;
}

.listen-hero,
.listen-card {
  border: 1px solid var(--readaria-border);
  border-radius: 24px;
  background: var(--readaria-surface);
  box-shadow: var(--readaria-card-shadow);
  padding: 18px;
}

.listen-card--compact {
  padding: 14px 16px;
}

.morning-card {
  background: linear-gradient(155deg, var(--readaria-accent-soft) 0%, var(--readaria-surface) 58%);
}

.morning-top-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.lang-pill {
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}

.listen-card--accent {
  background: linear-gradient(180deg, var(--readaria-accent-soft), var(--readaria-surface));
}

.section-kicker {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.12em;
  color: var(--readaria-accent);
  font-weight: 700;
  margin: 0 0 6px;
}

.listen-hero h1,
.listen-card h2 {
  font-family: var(--readaria-serif);
  font-weight: 600;
  color: var(--readaria-ink);
}

.listen-hero h1 {
  font-size: clamp(21px, 5.6vw, 26px);
  line-height: 1.24;
  margin: 0 0 8px;
}

.listen-card h2 {
  font-size: clamp(17px, 4.6vw, 20px);
  line-height: 1.24;
  margin: 0;
}

.listen-hero p,
.empty-state p,
.podcast-highlight p,
.compact-empty-hint {
  color: var(--readaria-muted);
  line-height: 1.55;
  margin: 0;
  font-size: 13px;
}

.hero-actions,
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.hero-actions {
  margin-top: 14px;
}

.hero-actions .van-button {
  flex: 1;
  min-width: 130px;
  min-height: 44px;
}

.soft-button {
  background: var(--readaria-elevated) !important;
  border-color: var(--readaria-border) !important;
  color: var(--readaria-ink) !important;
}

.text-link-btn {
  border: none;
  background: transparent;
  color: var(--readaria-accent);
  font-size: 13px;
  font-weight: 600;
  padding: 4px 2px;
  white-space: nowrap;
}

.radio-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-top: 12px;
}

.radio-tile {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  border-radius: 16px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  text-align: left;
  transition: transform 0.12s ease, border-color 0.15s ease;
}

.radio-tile:active:not(:disabled) {
  transform: scale(0.97);
  border-color: var(--readaria-accent);
}

.radio-icon {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--readaria-accent-soft);
  display: grid;
  place-items: center;
  font-size: 17px;
  flex-shrink: 0;
}

.radio-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.radio-copy strong {
  font-size: 13px;
  font-weight: 700;
  color: var(--readaria-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.radio-copy small {
  font-size: 11px;
  color: var(--readaria-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.empty-state {
  display: grid;
  gap: 12px;
  margin-top: 10px;
  margin-bottom: 12px;
}

.queue-list,
.earlier-list {
  display: grid;
  gap: 8px;
  margin-top: 12px;
}

.queue-item,
.earlier-item,
.podcast-highlight {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--readaria-border);
}

.queue-list .queue-item {
  background: var(--readaria-surface);
}

.queue-play-btn {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-accent);
  display: grid;
  place-items: center;
  flex-shrink: 0;
  cursor: pointer;
  padding: 0;
}

.queue-delete-btn {
  height: 100%;
}

.queue-item.playing {
  color: var(--readaria-accent);
}

.queue-index,
.podcast-mark {
  width: 30px;
  height: 30px;
  border-radius: 999px;
  display: grid;
  place-items: center;
  background: var(--readaria-accent-soft);
  color: var(--readaria-accent);
  font-weight: 700;
  font-size: 12px;
  flex-shrink: 0;
}

.queue-body {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 3px;
}

.queue-body strong,
.earlier-item strong,
.podcast-highlight strong {
  color: var(--readaria-ink);
  font-size: 14px;
}

.queue-body span,
.earlier-item span {
  color: var(--readaria-muted);
  font-size: 12px;
}

.earlier-item {
  justify-content: space-between;
  cursor: pointer;
}

.offline-title {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.offline-del-btn {
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-muted);
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 12px;
  flex-shrink: 0;
}

.clear-button {
  margin-top: 4px;
  border: 0;
  background: transparent;
  color: var(--readaria-muted);
  font-size: 13px;
  text-align: left;
  padding: 6px 0;
}

.loading {
  display: flex;
  justify-content: center;
  padding: 24px 0;
}

@media (min-width: 768px) {
  .listen-content {
    max-width: 820px;
    margin: 0 auto;
    padding: 22px 24px 36px;
  }

  .radio-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>
