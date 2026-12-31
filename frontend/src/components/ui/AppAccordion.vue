<script setup>
import { ref, watch } from 'vue'
import AppCard from './AppCard.vue'

const props = defineProps({
  title: {
    type: String,
    required: true,
  },
  icon: {
    type: String,
    default: '',
  },
  badge: {
    type: [String, Number],
    default: null,
  },
  modelValue: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['update:modelValue'])
const open = ref(props.modelValue)

watch(
  () => props.modelValue,
  (val) => {
    open.value = val
  }
)

function toggle() {
  open.value = !open.value
  emit('update:modelValue', open.value)
}
</script>

<template>
  <AppCard padding="none">
    <button
      type="button"
      class="ds-acc-trigger"
      :aria-expanded="open"
      @click="toggle"
    >
      <span class="ds-acc-left">
        <span v-if="icon" class="ds-acc-icon">{{ icon }}</span>
        <span class="ds-acc-title">{{ title }}</span>
        <span v-if="badge !== null && badge !== ''" class="ds-acc-badge">{{ badge }}</span>
      </span>
      <van-icon :name="open ? 'arrow-up' : 'arrow-down'" class="ds-acc-chevron" />
    </button>
    <div v-if="open" class="ds-acc-body">
      <slot />
    </div>
  </AppCard>
</template>

<style scoped>
.ds-acc-trigger {
  width: 100%;
  min-height: 50px;
  padding: 13px 16px;
  border: none;
  background: transparent;
  color: var(--readaria-ink);
  font-size: 14px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  cursor: pointer;
}

.ds-acc-trigger:active {
  background: var(--readaria-elevated);
}

.ds-acc-left {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.ds-acc-icon {
  font-size: 15px;
  flex-shrink: 0;
}

.ds-acc-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ds-acc-badge {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: var(--radius-pill, 999px);
  background: var(--readaria-accent-soft);
  color: var(--readaria-accent);
  flex-shrink: 0;
}

.ds-acc-chevron {
  color: var(--readaria-muted);
  font-size: 14px;
  flex-shrink: 0;
}

.ds-acc-body {
  border-top: 1px solid var(--readaria-border);
}
</style>
