<script setup>
import { ref, watch } from 'vue'
import { showToast } from 'vant'
import { useDialoguePlayerStore } from '@/stores/dialoguePlayerStore'
import { useBreakpoint } from '@/composables/useBreakpoint'
import { askDialogueHost, generateDialogueScript } from '@/api/omlx'
import { activateAudioSource } from '@/composables/useAudioCoordinator'
import { AppButton } from '@/components/ui'

const dialogueStore = useDialoguePlayerStore()
const { isMobile } = useBreakpoint()

const dialogueQuestion = ref('')
const dialogueAnswer = ref(null)
const askingDialogue = ref(false)

const formatClock = (sec) => {
  const s = Math.max(0, Math.floor(Number(sec) || 0))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m}:${String(r).padStart(2, '0')}`
}

watch(
  () => dialogueStore.activeDialogue?.cache_key,
  () => {
    dialogueAnswer.value = null
    dialogueQuestion.value = ''
  }
)

watch(
  () => dialogueStore.activeTurnIndex,
  (idx) => {
    if (dialogueStore.isSheetOpen) {
      document.getElementById(`dlg-turn-${idx}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
  }
)

function pauseDialogueForQuestion() {
  dialogueStore.pause()
}

async function submitDialogueQuestion() {
  const q = dialogueQuestion.value.trim()
  if (!q || askingDialogue.value || !dialogueStore.activeDialogue) return
  askingDialogue.value = true
  try {
    const res = await askDialogueHost({
      question: q,
      podcast_title: dialogueStore.activeDialogue.podcast_title || 'BlinkCast Dialogue',
      turns: dialogueStore.activeDialogue.turns || [],
      reading_level: dialogueStore.activeDialogue.reading_level || 'B2'
    })
    dialogueAnswer.value = res?.data || res
  } catch (err) {
    showToast(err?.response?.data?.detail || '主播答疑暂不可用')
  } finally {
    askingDialogue.value = false
  }
}

async function handleToggleOffline() {
  try {
    const cached = await dialogueStore.toggleOfflineCache()
    showToast(cached ? '已缓存到本地，断网/地铁也能秒播' : '已移除本地离线缓存')
  } catch {
    showToast('离线缓存失败，请稍后重试')
  }
}

async function toggleDialogueLang() {
  const dlg = dialogueStore.activeDialogue
  if (!dlg?.source_article_id || dialogueStore.isPreparingScript) return
  const next = (dlg.lang || 'en') === 'zh' ? 'en' : 'zh'
  dialogueStore.primeAudioGesture()
  activateAudioSource('dialogue')
  dialogueStore.isPreparingScript = true
  try {
    const res = await generateDialogueScript({
      article_id: dlg.source_article_id,
      title: dlg.source_title || dlg.podcast_title,
      reading_level: dlg.reading_level || 'B2',
      lang: next
    })
    const nextDlg = res?.data || res
    nextDlg.source_article_id = dlg.source_article_id
    nextDlg.source_title = dlg.source_title
    dialogueStore.isPreparingScript = false
    await dialogueStore.startDialogue(nextDlg, true)
  } catch (err) {
    dialogueStore.isPreparingScript = false
    showToast(err?.response?.data?.detail || '切换语言失败')
  }
}
</script>

<template>
  <van-popup
    v-model:show="dialogueStore.isSheetOpen"
    :position="isMobile ? 'bottom' : 'center'"
    round
    safe-area-inset-bottom
    teleport="body"
    :class="isMobile ? '' : 'responsive-center-popup'"
  >
    <div class="dialogue-sheet">
      <div v-if="isMobile" class="sheet-handle"></div>
      <div class="sheet-header">
        <h3>🎙️ {{ dialogueStore.activeDialogue?.podcast_title || 'NotebookLM 双人播客' }}</h3>
        <div class="sheet-header-right">
          <button
            v-if="dialogueStore.activeDialogue?.source_article_id"
            type="button"
            class="dlg-pill-btn"
            :disabled="dialogueStore.isPreparingScript"
            @click="toggleDialogueLang"
          >
            {{ (dialogueStore.activeDialogue?.lang || 'en') === 'zh' ? '切英文' : '切中文' }}
          </button>
          <button
            type="button"
            class="sheet-close-btn"
            aria-label="关闭"
            @click="dialogueStore.isSheetOpen = false"
          >
            <van-icon name="cross" size="16" />
          </button>
        </div>
      </div>

      <div v-if="dialogueStore.isPreparingScript" class="dialogue-loading-state">
        <van-loading size="28" color="var(--readaria-accent)" />
        <p>Jack &amp; Rose 正在为你准备双人播客对话...</p>
      </div>

      <div v-else-if="dialogueStore.activeDialogue" class="dialogue-body">
        <!-- 1. 顶部播控区：进度滑块 + 实时时间刻度 + 居中核心三键 + 轻量工具胶囊 -->
        <div class="dlg-deck">
          <div class="dlg-slider-wrap">
            <van-slider
              :model-value="dialogueStore.progress"
              :min="0"
              :max="100"
              bar-height="4px"
              button-size="16px"
              active-color="var(--readaria-accent)"
              inactive-color="var(--readaria-border)"
              @change="(val) => dialogueStore.seekToPercent(val)"
            />
            <div class="dlg-time-row">
              <span>{{ formatClock(dialogueStore.currentTime) }}</span>
              <span v-if="dialogueStore.activeDialogue.turns?.length" class="dlg-turn-counter">
                第 {{ dialogueStore.activeTurnIndex + 1 }} / {{ dialogueStore.activeDialogue.turns.length }} 轮
              </span>
              <span>{{ dialogueStore.duration > 0 ? formatClock(dialogueStore.duration) : '--:--' }}</span>
            </div>
          </div>

          <div class="dlg-transport">
            <button type="button" class="dlg-step-btn" aria-label="上一句" @click="dialogueStore.stepTurn(-1)">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor">
                <path d="M6 5h2v14H6V5zm3.5 7 8.5 6V6l-8.5 6z" />
              </svg>
            </button>

            <button
              type="button"
              class="dlg-main-play"
              :disabled="dialogueStore.isLoading"
              :aria-label="dialogueStore.isPlaying ? '暂停' : '播放'"
              @click="dialogueStore.togglePlayPause()"
            >
              <van-loading v-if="dialogueStore.isLoading" size="22" color="#fffaf3" />
              <svg v-else-if="!dialogueStore.isPlaying" viewBox="0 0 24 24" width="24" height="24" fill="#fffaf3" style="margin-left: 2px;">
                <path d="M8 5.14v14l11-7-11-7z" />
              </svg>
              <svg v-else viewBox="0 0 24 24" width="22" height="22" fill="#fffaf3">
                <rect x="6" y="5" width="4.5" height="14" rx="1.4" />
                <rect x="13.5" y="5" width="4.5" height="14" rx="1.4" />
              </svg>
            </button>

            <button type="button" class="dlg-step-btn" aria-label="下一句" @click="dialogueStore.stepTurn(1)">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor">
                <path d="M16 5h2v14h-2V5zM6 18l8.5-6L6 6v12z" />
              </svg>
            </button>
          </div>

          <div class="dlg-utility-row">
            <button type="button" class="dlg-pill-btn" @click="dialogueStore.seekRelative(-5)">↺ -5s</button>
            <button type="button" class="dlg-pill-btn" @click="dialogueStore.cycleSpeed()">
              {{ dialogueStore.playbackRate }}x 倍速
            </button>
            <button
              v-if="dialogueStore.activeDialogue?.audio_url"
              type="button"
              class="dlg-pill-btn"
              :class="{ active: dialogueStore.offlineCachedFlag }"
              :disabled="dialogueStore.isCachingOffline"
              @click="handleToggleOffline"
            >
              {{ dialogueStore.isCachingOffline ? '缓存中...' : (dialogueStore.offlineCachedFlag ? '✓ 已离线' : '📥 离线') }}
            </button>
            <button type="button" class="dlg-pill-btn" @click="dialogueStore.isSheetOpen = false">
              后台听
            </button>
          </div>
        </div>

        <p class="dialogue-hint">
          {{ dialogueStore.isTurnStreaming ? '⚡ 流式边合成边播 · 点任意对话可立即跳播' : '点任意对话可立即跳播 · 收起弹窗可后台边听边逛' }}
        </p>

        <!-- 2. 逐句对话高亮列表 -->
        <div v-if="dialogueStore.activeDialogue.turns?.length" class="dialogue-turns">
          <div
            v-for="turn in dialogueStore.activeDialogue.turns"
            :key="turn.index"
            :id="`dlg-turn-${turn.index}`"
            class="dialogue-turn"
            :class="[turn.speaker, { 'is-speaking': dialogueStore.activeTurnIndex === turn.index }]"
            @click="dialogueStore.seekToTurn(turn)"
          >
            <div class="turn-head">
              <span class="turn-speaker">{{ turn.speaker === 'jack' ? 'Jack' : 'Rose' }}</span>
              <span v-if="dialogueStore.activeTurnIndex === turn.index" class="turn-live">● 正在朗读</span>
            </div>
            <p class="turn-en">{{ turn.text }}</p>
            <p v-if="turn.translation_zh" class="turn-zh">{{ turn.translation_zh }}</p>
          </div>
        </div>

        <!-- 3. 随时向主播 Rose 提问 -->
        <div class="dialogue-qa-box">
          <div class="dialogue-qa-row">
            <input
              v-model="dialogueQuestion"
              type="text"
              class="dialogue-qa-input"
              placeholder="随时暂停向主播 Rose 提问（中文即可）..."
              @focus="pauseDialogueForQuestion"
              @keyup.enter="submitDialogueQuestion"
            />
            <AppButton
              variant="primary"
              size="sm"
              :pill="false"
              :loading="askingDialogue"
              :disabled="!dialogueQuestion.trim()"
              class="dialogue-qa-send"
              @click="submitDialogueQuestion"
            >
              提问
            </AppButton>
          </div>
          <div v-if="dialogueAnswer" class="dialogue-qa-answer">
            <p class="qa-reply">🎙️ Rose：{{ dialogueAnswer.answer_zh }}</p>
            <p v-if="dialogueAnswer.key_takeaway" class="qa-takeaway">💡 {{ dialogueAnswer.key_takeaway }}</p>
          </div>
        </div>
      </div>
    </div>
  </van-popup>
</template>

<style scoped>
.dialogue-sheet {
  max-height: 84dvh;
  display: flex;
  flex-direction: column;
  padding: 12px 16px 20px;
  background: var(--readaria-surface);
  color: var(--readaria-ink);
}

.sheet-handle {
  width: 38px;
  height: 4px;
  border-radius: 999px;
  background: var(--readaria-border);
  margin: 0 auto 12px;
}

.sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}

.sheet-header h3 {
  margin: 0;
  font-family: var(--readaria-serif);
  font-size: 16px;
  font-weight: 700;
  color: var(--readaria-ink);
  line-height: 1.35;
}

.sheet-header-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.sheet-close-btn {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-muted);
  display: grid;
  place-items: center;
  cursor: pointer;
}

.dialogue-loading-state {
  padding: 36px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: var(--readaria-muted);
  font-size: 14px;
}

.dialogue-body {
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.dlg-deck {
  padding: 14px 14px 12px;
  border-radius: var(--radius-md, 16px);
  background: var(--readaria-elevated);
  border: 1px solid var(--readaria-border);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.dlg-slider-wrap {
  padding: 2px 2px 0;
}

.dlg-time-row {
  margin-top: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 11px;
  color: var(--readaria-muted);
  font-variant-numeric: tabular-nums;
}

.dlg-turn-counter {
  color: var(--readaria-accent);
  font-weight: 600;
}

.dlg-transport {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 24px;
}

.dlg-step-btn {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-surface);
  color: var(--readaria-ink);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: transform 0.12s ease;
}

.dlg-step-btn:active {
  transform: scale(0.92);
}

.dlg-main-play {
  width: 54px;
  height: 54px;
  border-radius: 50%;
  border: none;
  background: var(--readaria-accent);
  color: #fffaf3;
  display: grid;
  place-items: center;
  cursor: pointer;
  box-shadow: 0 8px 20px rgba(199, 91, 57, 0.34);
  transition: transform 0.12s ease;
}

.dlg-main-play:active:not(:disabled) {
  transform: scale(0.94);
}

.dlg-utility-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  flex-wrap: wrap;
}

.dlg-pill-btn {
  height: 30px;
  padding: 0 11px;
  border-radius: var(--radius-pill, 999px);
  border: 1px solid var(--readaria-border);
  background: var(--readaria-surface);
  color: var(--readaria-ink);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease;
}

.dlg-pill-btn.active {
  border-color: var(--readaria-accent);
  color: var(--readaria-accent);
  background: var(--readaria-accent-soft);
}

.dialogue-hint {
  margin: 0;
  font-size: 12px;
  color: var(--readaria-muted);
  text-align: center;
}

.dialogue-turns {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.dialogue-turn {
  padding: 12px 14px;
  border-radius: var(--radius-md, 16px);
  background: var(--readaria-elevated);
  border: 1px solid var(--readaria-border);
  cursor: pointer;
  transition: border-color 0.2s ease, background 0.2s ease;
}

.dialogue-turn.is-speaking {
  border-color: var(--readaria-accent);
  background: var(--readaria-accent-soft);
}

.turn-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.turn-speaker {
  font-size: 12px;
  font-weight: 700;
  color: var(--readaria-accent);
}

.turn-live {
  font-size: 11px;
  font-weight: 600;
  color: var(--readaria-accent);
}

.turn-en {
  margin: 0;
  font-size: 14px;
  line-height: 1.55;
  color: var(--readaria-ink);
}

.turn-zh {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--readaria-muted);
}

.dialogue-qa-box {
  margin-top: 2px;
  padding-top: 12px;
  border-top: 1px solid var(--readaria-border);
}

.dialogue-qa-row {
  display: flex;
  gap: 8px;
}

.dialogue-qa-input {
  flex: 1;
  min-width: 0;
  height: 40px;
  padding: 0 12px;
  border-radius: var(--radius-sm, 12px);
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 13px;
}

.dialogue-qa-send {
  height: 40px !important;
  min-height: 40px !important;
  border-radius: var(--radius-sm, 12px) !important;
  flex-shrink: 0;
}

.dialogue-qa-answer {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-sm, 12px);
  background: var(--readaria-elevated);
  border: 1px solid var(--readaria-border);
}

.qa-reply {
  margin: 0;
  font-size: 13px;
  line-height: 1.55;
  color: var(--readaria-ink);
}

.qa-takeaway {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--readaria-accent);
}
</style>
