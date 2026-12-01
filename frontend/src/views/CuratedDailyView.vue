<template>
  <div class="curated-daily-page">
    <van-nav-bar title="每日外刊精选" left-arrow @click-left="$router.back()">
      <template #right>
        <van-button size="mini" type="primary" plain :loading="refreshing" @click="handleRefresh">
          刷新今日
        </van-button>
      </template>
    </van-nav-bar>

    <!-- 发音人与播放模式控制栏 -->
    <div class="control-bar">
      <div class="control-group">
        <span class="label">发音人</span>
        <van-button
          v-for="voice in voices"
          :key="voice.id"
          size="mini"
          :type="playerStore.selectedVoiceId === voice.id ? 'primary' : 'default'"
          @click="selectVoice(voice.id)"
        >
          {{ voice.name }}
        </van-button>
      </div>
      <div class="control-group">
        <span class="label">播放模式</span>
        <van-button size="mini" type="success" plain @click="handleCyclePlayMode">
          {{ playModeLabel }}
        </van-button>
        <van-button
          size="mini"
          type="primary"
          :disabled="currentArticles.length === 0"
          @click="playAllInTopic"
        >
          连播本主题 ({{ currentArticles.length }})
        </van-button>
      </div>
    </div>

    <!-- 5 主题切换 -->
    <van-tabs v-model:active="activeTopic" sticky>
      <van-tab
        v-for="topic in topics"
        :key="topic.id"
        :name="topic.id"
        :title="topic.name_zh"
      >
        <div v-if="loading" class="loading-wrap">
          <van-loading size="24px" vertical>加载今日精选...</van-loading>
        </div>

        <van-empty
          v-else-if="currentArticles.length === 0"
          description="今日暂无精选文章，点击右上角「刷新今日」抓取"
        />

        <div v-else class="article-list">
          <div
            v-for="article in currentArticles"
            :key="article.id"
            class="article-card"
          >
            <div class="card-header">
              <span class="rank-badge">#{{ article.rank }}</span>
              <span class="source-name">{{ article.source || topic.name_en }}</span>
              <span v-if="article.reading_time" class="read-time">
                {{ article.reading_time }} min
              </span>
            </div>
            <h3 class="article-title" @click="openStudy(article.id)">
              {{ article.title }}
            </h3>
            <p v-if="article.summary" class="article-summary">
              {{ article.summary }}
            </p>
            <div class="card-actions">
              <van-button size="small" type="primary" icon="play-circle-o" @click="playSingle(article)">
                {{ playerStore.selectedVoiceId.toUpperCase() }} 朗读
              </van-button>
              <van-button size="small" plain type="primary" icon="notes-o" @click="openStudy(article.id)">
                分级精读 / 生词
              </van-button>
            </div>
          </div>
        </div>
      </van-tab>
    </van-tabs>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import {
  getAvailableVoices,
  getDailyCuratedArticles,
  prepareArticleTTS,
  refreshDailyCurated,
  setServerPlaybackMode
} from '@/api/learning'
import { usePlayerStore } from '@/stores/playerStore'

const router = useRouter()
const playerStore = usePlayerStore()

const loading = ref(false)
const refreshing = ref(false)
const activeTopic = ref('tech')
const topics = ref([
  { id: 'tech', name_zh: '科技', name_en: 'Technology' },
  { id: 'finance', name_zh: '财经', name_en: 'Finance' },
  { id: 'sports', name_zh: '体育', name_en: 'Sports' },
  { id: 'lifestyle', name_zh: '生活', name_en: 'Lifestyle' },
  { id: 'travel', name_zh: '旅行', name_en: 'Travel' }
])
const articlesByTopic = ref({})
const voices = ref([
  { id: 'jack', name: 'Jack' },
  { id: 'rose', name: 'Rose' },
  { id: 'oliver', name: 'Oliver' },
  { id: 'emma', name: 'Emma' }
])

const currentArticles = computed(() => articlesByTopic.value[activeTopic.value] || [])

const playModeLabel = computed(() => {
  if (playerStore.playMode === 'single_once') return '只播一篇'
  if (playerStore.playMode === 'single_loop') return '单篇循环'
  return '列表连播'
})

async function loadData() {
  loading.value = true
  try {
    const [curatedRes, voicesRes] = await Promise.all([
      getDailyCuratedArticles(),
      getAvailableVoices().catch(() => null)
    ])
    const data = curatedRes?.data || curatedRes
    if (data?.topics?.length) topics.value = data.topics
    articlesByTopic.value = data?.articles_by_topic || {}
    const vData = voicesRes?.data || voicesRes
    if (vData?.voices?.length) voices.value = vData.voices
  } catch (err) {
    showToast('加载每日精选失败')
  } finally {
    loading.value = false
  }
}

async function handleRefresh() {
  refreshing.value = true
  try {
    await refreshDailyCurated()
    await loadData()
    showToast('已更新今日 5 主题精选')
  } catch {
    showToast('刷新失败，请检查后端网络')
  } finally {
    refreshing.value = false
  }
}

function selectVoice(voiceId) {
  playerStore.setSelectedVoice(voiceId)
  showToast(`已切换发音人：${voiceId}`)
}

async function handleCyclePlayMode() {
  const next = playerStore.cyclePlayMode()
  try {
    await setServerPlaybackMode(next)
  } catch {
    // non-blocking
  }
  showToast(`播放模式：${playModeLabel.value}`)
}

async function playSingle(article) {
  try {
    await prepareArticleTTS(article.id, playerStore.selectedVoiceId)
  } catch {
    // Fallback to playerStore local/standard TTS pipeline
  }
  await playerStore.playArticle(article)
}

async function playAllInTopic() {
  if (!currentArticles.value.length) return
  playerStore.setPlayMode('sequential')
  await playerStore.playFromList(currentArticles.value, 0)
}

function openStudy(articleId) {
  router.push({ name: 'learning-hub', query: { articleId } })
}

onMounted(loadData)
</script>

<style scoped>
.curated-daily-page {
  min-height: 100vh;
  background: var(--van-background, #f7f8fa);
  padding-bottom: 88px;
}
.control-bar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 14px;
  background: #fff;
  border-bottom: 1px solid #eee;
}
.control-group {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.label {
  font-size: 12px;
  color: #666;
  margin-right: 4px;
}
.loading-wrap {
  padding: 40px 0;
  text-align: center;
}
.article-list {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.article-card {
  background: #fff;
  border-radius: 12px;
  padding: 14px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
}
.card-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #888;
  margin-bottom: 6px;
}
.rank-badge {
  background: #e8f3ff;
  color: #1989fa;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 6px;
}
.read-time {
  margin-left: auto;
}
.article-title {
  margin: 0 0 6px;
  font-size: 16px;
  line-height: 1.4;
  color: #1a1a1a;
}
.article-summary {
  margin: 0 0 10px;
  font-size: 13px;
  color: #666;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.card-actions {
  display: flex;
  gap: 8px;
}
</style>
