<script setup>
import { ref, watch } from 'vue'
import { showToast } from 'vant'
import { useDialoguePlayerStore } from '@/stores/dialoguePlayerStore'
import { useBreakpoint } from '@/composables/useBreakpoint'
import { askDialogueHost, generateDialogueScript } from '@/api/omlx'
import { activateAudioSource } from '@/composables/useAudioCoordinator'

const dialogueStore = useDialoguePlayerStore()
const { isMobile } = useBreakpoint()

const dialogueQuestion = ref('')
const dialogueAnswer = ref(null)
const askingDialogue = ref(false)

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
            class="dlg-ctrl-btn"
            :disabled="dialogueStore.isPreparingScript"
            @click="toggleDialogueLang"
          >
            {{ (dialogueStore.activeDialogue?.lang || 'en') === 'zh' ? '切英文' : '切中文' }}
          </button>
          <van-icon name="cross" size="18" @click="dialogueStore.isSheetOpen = false" />
        </div>
      </div>

      <div v-if="dialogueStore.isPreparingScript" class="dialogue-loading-state">
        <van-loading size="28" color="var(--readaria-accent)" />
        <p>Jack &amp; Rose 正在为你准备双人播客对话...</p>
      </div>

      <div v-else-if="dialogueStore.activeDialogue" class="dialogue-body">
        <div class="dialogue-controls-bar">
          <button type="button" class="dlg-ctrl-btn" aria-label="上一句" @click="dialogueStore.stepTurn(-1)">⏮</button>
          <button type="button" class="dlg-ctrl-btn" @click="dialogueStore.seekRelative(-5)">-5s</button>
          <button
            type="button"
            class="dlg-ctrl-play"
            :disabled="dialogueStore.isLoading"
            @click="dialogueStore.togglePlayPause()"
          >
            <van-loading v-if="dialogueStore.isLoading" size="16" color="#fbf7f0" />
            <span v-else>{{ dialogueStore.isPlaying ? '暂停' : '播放' }}</span>
          </button>
          <button type="button" class="dlg-ctrl-btn" aria-label="下一句" @click="dialogueStore.stepTurn(1)">⏭</button>
          <button type="button" class="dlg-ctrl-btn" @click="dialogueStore.cycleSpeed()">
            {{ dialogueStore.playbackRate }}x
          </button>
          <button
            v-if="dialogueStore.activeDialogue?.audio_url"
            type="button"
            class="dlg-ctrl-btn"
            :disabled="dialogueStore.isCachingOffline"
            @click="handleToggleOffline"
          >
            {{ dialogueStore.isCachingOffline ? '缓存中' : (dialogueStore.offlineCachedFlag ? '✓ 已离线' : '离线') }}
          </button>
          <button type="button" class="dlg-ctrl-btn" @click="dialogueStore.isSheetOpen = false">
            后台
          </button>
        </div>

        <div class="dlg-slider-wrap">
          <van-slider
            :model-value="dialogueStore.progress"
            :min="0"
            :max="100"
            bar-height="4px"
            button-size="14px"
            active-color="#c75b39"
            inactive-color="rgba(23, 33, 48, 0.14)"
            @change="(val) => dialogueStore.seekToPercent(val)"
          />
        </div>

        <p class="dialogue-hint">
          {{ dialogueStore.isTurnStreaming ? '⚡ 流式边合成边播 · 点任意对话可立即跳播' : '点任意对话可立即跳播 · 收起弹窗可后台边听边逛' }}
        </p>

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
              <span v-if="dialogueStore.activeTurnIndex === turn.index" class="turn-live">正在朗读</span>
            </div>
            <p class="turn-en">{{ turn.text }}</p>
            <p v-if="turn.translation_zh" class="turn-zh">{{ turn.translation_zh }}</p>
          </div>
        </div>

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
            <button
              type="button"
              class="dialogue-qa-send"
              :disabled="askingDialogue || !dialogueQuestion.trim()"
              @click="submitDialogueQuestion"
            >
              {{ askingDialogue ? '思考中...' : '提问' }}
            </button>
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
  max-height: 82dvh;
  display: flex;
  flex-direction: column;
  padding: 14px 18px 22px;
  background: var(--readaria-surface);
  color: var(--readaria-ink);
}

.sheet-handle {
  width: 36px;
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
  font-size: 15px;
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
  gap: 10px;
}

.dialogue-controls-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: nowrap;
  overflow-x: auto;
}

.dlg-ctrl-play {
  flex: 1;
  min-width: 68px;
  height: 38px;
  border: none;
  border-radius: 999px;
  background: var(--readaria-accent);
  color: #fffaf3;
  font-size: 13px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.dlg-ctrl-btn {
  height: 36px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}

.dlg-slider-wrap {
  padding: 4px 4px;
}

.dialogue-hint {
  margin: 0;
  font-size: 12px;
  color: var(--readaria-muted);
}

.dialogue-turns {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.dialogue-turn {
  padding: 12px 14px;
  border-radius: 14px;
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
  margin-top: 4px;
  padding-top: 10px;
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
  border-radius: 12px;
  border: 1px solid var(--readaria-border);
  background: var(--readaria-elevated);
  color: var(--readaria-ink);
  font-size: 13px;
}

.dialogue-qa-send {
  height: 40px;
  padding: 0 14px;
  border-radius: 12px;
  border: none;
  background: var(--readaria-cta-bg);
  color: var(--readaria-cta-fg);
  font-size: 13px;
  font-weight: 600;
  flex-shrink: 0;
}

.dialogue-qa-answer {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 12px;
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
