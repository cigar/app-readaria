<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { fetchDemoContent } from './api'
import { demoApiBaseUrl } from './config'
import DemoPodcastPlayer from './DemoPodcastPlayer.vue'

const copy = {
  en: {
    kicker: 'Readaria / Public demo',
    heroTitle: 'Read less.',
    heroAccent: 'Understand more.',
    heroCopy: 'Real AI-generated podcasts and article summaries, with full-text reading and curated answers — no API key required.',
    languageLabel: 'Language',
    featuredPodcast: 'Featured podcast',
    featuredReading: 'Featured reading',
    questions: 'Curated Q&A',
    readArticle: 'Read article',
    hideArticle: 'Hide article',
    openOriginal: 'Open original',
    articleAudio: 'Article audio',
    videoHeading: 'Watch the demo',
    videoCaption: 'RSS reading, AI summaries and multi-speaker podcasts — in 80 seconds.',
    audioUnsupported: 'Your browser does not support audio playback.',
    selfHost: 'Self-host Readaria — free and open source',
    loading: 'Loading featured content…',
    empty: 'Demo content is being prepared. Please check back soon.',
    loadError: 'Demo content could not be loaded. Please try again later.',
  },
  zh: {
    kicker: 'Readaria / 公开演示',
    heroTitle: '少读一点。',
    heroAccent: '懂得更多。',
    heroCopy: '真实 AI 播客与文章摘要，支持全文阅读与精选问答，无需 API Key。',
    languageLabel: '语言',
    featuredPodcast: '精选播客',
    featuredReading: '精选阅读',
    questions: '精选问答',
    readArticle: '阅读全文',
    hideArticle: '收起全文',
    openOriginal: '查看原文',
    articleAudio: '文章朗读',
    videoHeading: '观看演示',
    videoCaption: '80 秒看懂 RSS 阅读、AI 摘要与多人播客。',
    audioUnsupported: '你的浏览器不支持音频播放。',
    selfHost: '免费自托管 Readaria — 开源且可掌控',
    loading: '正在加载精选内容…',
    empty: '演示内容正在准备中，请稍后再来看看。',
    loadError: '演示内容暂时无法加载，请稍后重试。',
  },
}

const route = useRoute()
const language = ref(route.query.lang === 'zh' ? 'zh' : 'en')
const podcasts = ref([])
const articles = ref([])
const loading = ref(true)
const loadError = ref(false)
const expandedArticles = reactive({})
const openQuestion = ref('')
let requestId = 0

const text = computed(() => copy[language.value])
const locale = computed(() => language.value === 'zh' ? 'zh-CN' : 'en-US')

async function loadContent() {
  const currentRequest = ++requestId
  loading.value = true
  loadError.value = false
  podcasts.value = []
  articles.value = []
  openQuestion.value = ''
  Object.keys(expandedArticles).forEach(key => delete expandedArticles[key])

  try {
    const data = await fetchDemoContent(language.value)
    if (currentRequest !== requestId) return
    podcasts.value = data.podcasts || []
    articles.value = data.articles || []
  } catch (_) {
    if (currentRequest === requestId) loadError.value = true
  } finally {
    if (currentRequest === requestId) loading.value = false
  }
}

watch(
  () => route.query.lang,
  lang => {
    language.value = lang === 'zh' ? 'zh' : 'en'
    loadContent()
  },
  { immediate: true },
)

function languageQuery(lang) {
  return { ...route.query, lang }
}

function formatDate(dateStr) {
  if (!dateStr) return ''
  const date = new Date(dateStr)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString(locale.value, { year: 'numeric', month: 'short', day: 'numeric' })
}

function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(Number(seconds))) return ''
  const total = Math.max(0, Math.floor(Number(seconds)))
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

function podcastMeta(podcast) {
  return [formatDate(podcast.created_at), formatDuration(podcast.duration)].filter(Boolean).join(' · ')
}

function articleParagraphs(article) {
  return (article.content || article.excerpt || '')
    .split(/\n\s*\n/)
    .map(paragraph => paragraph.trim())
    .filter(Boolean)
}

function articleAudioUrl(article) {
  return `${demoApiBaseUrl}${article.audio_url}`
}

function toggleArticle(demoId) {
  expandedArticles[demoId] = !expandedArticles[demoId]
}

function questionKey(shareToken, index) {
  return `${shareToken}:${index}`
}

function toggleQuestion(key) {
  openQuestion.value = openQuestion.value === key ? '' : key
}
</script>

<template>
  <main class="demo-page">
    <header class="demo-hero">
      <div class="hero-topline">
        <p class="kicker">{{ text.kicker }}</p>
        <nav class="language-switch" :aria-label="text.languageLabel">
          <RouterLink
            :class="{ active: language === 'en' }"
            :to="{ path: route.path, query: languageQuery('en') }"
          >EN</RouterLink>
          <span aria-hidden="true">/</span>
          <RouterLink
            :class="{ active: language === 'zh' }"
            :to="{ path: route.path, query: languageQuery('zh') }"
          >中文</RouterLink>
        </nav>
      </div>
      <h1>{{ text.heroTitle }}<br><em>{{ text.heroAccent }}</em></h1>
      <p class="hero-copy">{{ text.heroCopy }}</p>
    </header>

    <section class="demo-video" :aria-label="text.videoHeading">
      <div class="section-heading">
        <h2>{{ text.videoHeading }}</h2>
      </div>
      <video
        class="demo-video-player"
        controls
        preload="none"
        playsinline
        :key="language"
        :poster="`${demoApiBaseUrl}/media/${language === 'zh' ? 'poster.png' : 'poster-en.png'}`"
        :src="`${demoApiBaseUrl}/media/${language === 'zh' ? 'readaria-demo-v1.mp4' : 'readaria-demo-en-v1.mp4'}`"
      >
        {{ text.audioUnsupported }}
      </video>
      <p class="video-caption">{{ text.videoCaption }}</p>
    </section>

    <section v-if="podcasts.length" class="featured-podcast" :aria-label="text.featuredPodcast">
      <div class="section-heading">
        <h2>{{ text.featuredPodcast }}</h2>
      </div>
      <article v-for="podcast in podcasts" :key="podcast.share_token" class="podcast-card">
        <h3>{{ podcast.title }}</h3>
        <p v-if="podcastMeta(podcast)" class="podcast-meta">{{ podcastMeta(podcast) }}</p>
        <p v-if="podcast.description" class="podcast-description">{{ podcast.description }}</p>

        <DemoPodcastPlayer :podcast="podcast" :language="language" />

        <div v-if="podcast.qa?.length" class="qa-list">
          <h4>{{ text.questions }}</h4>
          <div
            v-for="(item, index) in podcast.qa"
            :key="questionKey(podcast.share_token, index)"
            class="qa-item"
          >
            <button
              type="button"
              class="qa-question"
              :aria-expanded="openQuestion === questionKey(podcast.share_token, index)"
              :aria-controls="`answer-${podcast.share_token}-${index}`"
              @click="toggleQuestion(questionKey(podcast.share_token, index))"
            >
              <span>{{ item.question }}</span>
              <span class="qa-icon" aria-hidden="true">
                {{ openQuestion === questionKey(podcast.share_token, index) ? '−' : '+' }}
              </span>
            </button>
            <p
              v-if="openQuestion === questionKey(podcast.share_token, index)"
              :id="`answer-${podcast.share_token}-${index}`"
              class="qa-answer"
            >{{ item.answer }}</p>
          </div>
        </div>
      </article>
    </section>

    <section class="featured-reading" :aria-label="text.featuredReading">
      <div class="section-heading">
        <h2>{{ text.featuredReading }}</h2>
      </div>

      <p v-if="loading" class="notice">{{ text.loading }}</p>
      <p v-else-if="loadError" class="notice error" role="alert">{{ text.loadError }}</p>
      <p v-else-if="!podcasts.length && !articles.length" class="notice">{{ text.empty }}</p>

      <article v-for="article in articles" :key="article.demo_id" class="featured-article">
        <p class="article-meta">
          <span class="source-name">{{ article.source_name }}</span>
          <span v-if="formatDate(article.published_at)">{{ formatDate(article.published_at) }}</span>
        </p>
        <h3>{{ article.title }}</h3>
        <p class="summary">{{ article.summary }}</p>

        <div v-if="article.audio_url" class="article-audio">
          <span class="audio-label">{{ text.articleAudio }}</span>
          <audio controls preload="none" :src="articleAudioUrl(article)">
            {{ text.audioUnsupported }}
          </audio>
        </div>

        <div class="article-actions">
          <button
            type="button"
            class="read-link"
            :aria-expanded="Boolean(expandedArticles[article.demo_id])"
            @click="toggleArticle(article.demo_id)"
          >
            {{ expandedArticles[article.demo_id] ? text.hideArticle : text.readArticle }}
          </button>
          <a
            v-if="article.original_url"
            class="original-link"
            :href="article.original_url"
            target="_blank"
            rel="noopener noreferrer"
          >{{ text.openOriginal }}</a>
        </div>

        <div v-if="expandedArticles[article.demo_id]" class="article-body">
          <p v-for="(paragraph, index) in articleParagraphs(article)" :key="index">{{ paragraph }}</p>
        </div>
      </article>
    </section>

    <footer class="selfhost-cta">
      <a
        class="selfhost-button"
        href="https://github.com/Blacksheeppy123/readaria"
        target="_blank"
        rel="noopener noreferrer"
      >{{ text.selfHost }}</a>
    </footer>
  </main>
</template>

<style scoped>
.demo-page {
  box-sizing: border-box;
  width: min(980px, 100%);
  min-height: 100%;
  margin: 0 auto;
  padding: 56px 28px 80px;
  color: var(--readaria-navy);
}

.demo-hero {
  max-width: 720px;
  margin-bottom: 56px;
}

.hero-topline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 14px;
}

.kicker {
  margin: 0 0 14px;
  color: var(--readaria-accent);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.17em;
  text-transform: uppercase;
}

.hero-topline .kicker {
  margin: 0;
}

.language-switch {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  gap: 8px;
  color: rgba(27, 41, 58, 0.42);
  font-size: 12px;
  font-weight: 700;
}

.language-switch a {
  color: rgba(27, 41, 58, 0.55);
  text-decoration: none;
}

.language-switch a.active {
  color: var(--readaria-accent);
}

h1 {
  margin: 0;
  font-family: Georgia, 'Times New Roman', serif;
  font-size: clamp(46px, 8vw, 82px);
  font-weight: 400;
  letter-spacing: -0.045em;
  line-height: 0.98;
}

h1 em {
  color: var(--readaria-accent);
  font-weight: 400;
}

.hero-copy {
  max-width: 600px;
  margin: 24px 0 0;
  color: rgba(27, 41, 58, 0.72);
  font-size: 16px;
  line-height: 1.75;
}

.featured-reading {
  margin-top: 56px;
}

.demo-video {
  margin-top: 40px;
}

.demo-video-player {
  display: block;
  width: min(760px, 100%);
  margin-top: 20px;
  border: 1px solid rgba(27, 41, 58, 0.18);
  border-radius: 6px;
  background: #000;
}

.video-caption {
  margin: 12px 0 0;
  color: rgba(27, 41, 58, 0.62);
  font-size: 13px;
}

.section-heading {
  padding-bottom: 12px;
  border-bottom: 2px solid var(--readaria-navy);
}

.section-heading h2 {
  margin: 0;
  color: var(--readaria-accent);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.17em;
  text-transform: uppercase;
}

.podcast-card,
.featured-article {
  padding: 28px 0;
  border-bottom: 1px solid rgba(27, 41, 58, 0.18);
}

h3 {
  margin: 0 0 12px;
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 26px;
  font-weight: 400;
  line-height: 1.2;
}

.podcast-meta {
  margin: 0 0 16px;
  color: rgba(27, 41, 58, 0.65);
  font-size: 13px;
}

.podcast-description {
  margin: 0 0 22px;
  color: rgba(27, 41, 58, 0.72);
  font-size: 14px;
  line-height: 1.75;
}

.qa-list {
  margin-top: 26px;
}

.qa-list h4 {
  margin: 0 0 10px;
  color: var(--readaria-accent);
  font-size: 11px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}

.qa-item {
  border-top: 1px solid rgba(27, 41, 58, 0.14);
}

.qa-item:last-child {
  border-bottom: 1px solid rgba(27, 41, 58, 0.14);
}

.qa-question {
  display: flex;
  width: 100%;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  padding: 16px 0;
  border: 0;
  background: transparent;
  color: var(--readaria-navy);
  font: inherit;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.55;
  text-align: left;
  cursor: pointer;
}

.qa-icon {
  flex-shrink: 0;
  color: var(--readaria-accent);
  font-size: 20px;
  font-weight: 400;
  line-height: 1;
}

.qa-answer {
  margin: -2px 0 18px;
  padding-right: 32px;
  color: rgba(27, 41, 58, 0.75);
  font-size: 14px;
  line-height: 1.75;
}

.article-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  margin: 0 0 8px;
  color: rgba(27, 41, 58, 0.58);
  font-size: 12px;
}

.source-name {
  color: var(--readaria-accent);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.11em;
  text-transform: uppercase;
}

.summary {
  margin: 0;
  color: rgba(27, 41, 58, 0.78);
  font-size: 14px;
  line-height: 1.75;
}

.article-audio {
  margin-top: 20px;
}

.audio-label {
  display: block;
  margin-bottom: 8px;
  color: rgba(27, 41, 58, 0.62);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.article-audio audio {
  display: block;
  width: 100%;
}

.article-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
  margin-top: 18px;
}

.read-link,
.original-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--readaria-accent);
  font: inherit;
  font-size: 13px;
  font-weight: 800;
  text-decoration: none;
  cursor: pointer;
}

.original-link {
  color: rgba(27, 41, 58, 0.62);
}

.article-body {
  margin-top: 24px;
  padding-top: 24px;
  border-top: 1px solid rgba(27, 41, 58, 0.14);
  color: rgba(27, 41, 58, 0.86);
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 17px;
  line-height: 1.85;
}

.article-body p {
  margin: 0 0 20px;
}

.article-body p:last-child {
  margin-bottom: 0;
}

.selfhost-cta {
  margin-top: 48px;
  text-align: center;
}

.selfhost-button {
  display: inline-block;
  padding: 13px 20px;
  border-radius: 4px;
  background: var(--readaria-navy);
  color: var(--readaria-paper);
  font-size: 14px;
  font-weight: 800;
  text-decoration: none;
}

.notice {
  margin: 0;
  padding: 24px 0;
  color: rgba(27, 41, 58, 0.68);
  font-size: 14px;
  line-height: 1.6;
}

.error {
  color: #a13224;
  font-size: 13px;
}

@media (max-width: 640px) {
  .demo-page { padding: 38px 18px 60px; }
  .demo-hero { margin-bottom: 42px; }
  .featured-reading { margin-top: 42px; }
  .hero-topline { align-items: flex-start; }
  h3 { font-size: 23px; }
}
</style>
