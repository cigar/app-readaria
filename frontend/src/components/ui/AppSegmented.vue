<script setup>
defineProps({
  modelValue: {
    type: [String, Number],
    required: true,
  },
  options: {
    type: Array,
    required: true, // [{ value, label, icon? }]
  },
  disabled: {
    type: Boolean,
    default: false,
  },
  ariaLabel: {
    type: String,
    default: '分段切换',
  },
})

const emit = defineEmits(['update:modelValue', 'change'])

function select(val) {
  emit('update:modelValue', val)
  emit('change', val)
}
</script>

<template>
  <div
    class="ds-segmented"
    role="tablist"
    :aria-label="ariaLabel"
    :style="{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }"
  >
    <button
      v-for="opt in options"
      :key="opt.value"
      type="button"
      role="tab"
      :aria-selected="modelValue === opt.value"
      class="ds-seg-btn"
      :class="{ active: modelValue === opt.value }"
      :disabled="disabled"
      @click="select(opt.value)"
    >
      <span v-if="opt.icon" class="ds-seg-icon">{{ opt.icon }}</span>
      <span class="ds-seg-label">{{ opt.label }}</span>
    </button>
  </div>
</template>

<style scoped>
.ds-segmented {
  display: grid;
  gap: 3px;
  padding: 3px;
  border-radius: 14px;
  background: var(--readaria-stone);
  border: 1px solid var(--readaria-border);
  width: 100%;
  box-sizing: border-box;
}

.ds-seg-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 34px;
  padding: 0 6px;
  border: none;
  border-radius: 11px;
  background: transparent;
  color: var(--readaria-muted);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  min-width: 0;
  cursor: pointer;
  transition: background var(--duration-fast, 140ms) ease,
              color var(--duration-fast, 140ms) ease,
              box-shadow var(--duration-fast, 140ms) ease;
}

.ds-seg-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.ds-seg-btn.active {
  background: var(--readaria-surface);
  color: var(--readaria-ink);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.ds-seg-label {
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
