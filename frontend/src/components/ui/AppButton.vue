<script setup>
defineProps({
  variant: {
    type: String,
    default: 'primary', // 'primary' | 'secondary' | 'ghost' | 'danger'
  },
  size: {
    type: String,
    default: 'md', // 'md' | 'sm'
  },
  block: {
    type: Boolean,
    default: false,
  },
  pill: {
    type: Boolean,
    default: true,
  },
  loading: {
    type: Boolean,
    default: false,
  },
  disabled: {
    type: Boolean,
    default: false,
  },
  type: {
    type: String,
    default: 'button',
  },
})
</script>

<template>
  <button
    :type="type"
    class="ds-btn"
    :class="[
      `ds-btn--${variant}`,
      `ds-btn--${size}`,
      { 'ds-btn--block': block, 'ds-btn--pill': pill }
    ]"
    :disabled="disabled || loading"
  >
    <van-loading v-if="loading" size="15" color="currentColor" class="ds-btn-spinner" />
    <span class="ds-btn-label"><slot /></span>
  </button>
</template>

<style scoped>
.ds-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border-radius: var(--radius-lg, 22px);
  border: 1px solid transparent;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  padding: 0 16px;
  min-width: 0;
  transition: transform var(--duration-fast, 140ms) ease,
              opacity var(--duration-fast, 140ms) ease,
              background var(--duration-fast, 140ms) ease,
              border-color var(--duration-fast, 140ms) ease;
}

.ds-btn--pill {
  border-radius: var(--radius-pill, 999px);
}

.ds-btn--md {
  min-height: var(--touch-md, 44px);
  font-size: 14px;
}

.ds-btn--sm {
  min-height: var(--touch-sm, 36px);
  font-size: 13px;
  padding: 0 13px;
}

.ds-btn--block {
  width: 100%;
  min-height: var(--touch-lg, 48px);
}

.ds-btn:active:not(:disabled) {
  transform: scale(0.98);
}

.ds-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.ds-btn--primary {
  background: var(--readaria-cta-bg);
  border-color: var(--readaria-cta-bg);
  color: var(--readaria-cta-fg);
}

.ds-btn--secondary {
  background: var(--readaria-elevated);
  border-color: var(--readaria-border);
  color: var(--readaria-ink);
}

.ds-btn--ghost {
  background: transparent;
  border-color: transparent;
  color: var(--readaria-accent);
  padding: 4px 6px;
  min-height: 32px;
}

.ds-btn--danger {
  background: var(--readaria-surface);
  border-color: var(--readaria-danger-border);
  color: var(--readaria-danger);
  box-shadow: var(--readaria-card-shadow);
}

.ds-btn--danger:active:not(:disabled) {
  background: var(--readaria-danger-soft);
}

.ds-btn-spinner {
  flex-shrink: 0;
}

.ds-btn-label {
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
