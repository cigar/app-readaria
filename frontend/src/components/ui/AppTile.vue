<script setup>
defineProps({
  icon: {
    type: String,
    default: '',
  },
  title: {
    type: String,
    required: true,
  },
  subtitle: {
    type: String,
    default: '',
  },
  loading: {
    type: Boolean,
    default: false,
  },
  disabled: {
    type: Boolean,
    default: false,
  },
  elevated: {
    type: Boolean,
    default: false, // false = standalone surface card; true = nested inside AppCard
  },
})
</script>

<template>
  <button
    type="button"
    class="ds-tile"
    :class="{ 'ds-tile--elevated': elevated }"
    :disabled="disabled || loading"
  >
    <span v-if="icon || loading" class="ds-tile-icon">
      <van-loading v-if="loading" size="16" color="var(--readaria-accent)" />
      <template v-else>{{ icon }}</template>
    </span>
    <span class="ds-tile-copy">
      <strong>{{ title }}</strong>
      <small v-if="subtitle">{{ subtitle }}</small>
    </span>
  </button>
</template>

<style scoped>
.ds-tile {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 11px;
  min-width: 0;
  border-radius: var(--radius-md, 16px);
  border: 1px solid var(--readaria-border);
  background: var(--readaria-surface);
  box-shadow: var(--readaria-card-shadow);
  text-align: left;
  cursor: pointer;
  transition: transform var(--duration-fast, 140ms) ease,
              border-color var(--duration-fast, 140ms) ease;
}

.ds-tile--elevated {
  background: var(--readaria-elevated);
  box-shadow: none;
  padding: 10px;
}

.ds-tile:active:not(:disabled) {
  transform: scale(0.97);
  border-color: var(--readaria-accent);
}

.ds-tile:disabled {
  opacity: 0.65;
  cursor: not-allowed;
}

.ds-tile-icon {
  width: 34px;
  height: 34px;
  border-radius: var(--radius-xs, 10px);
  background: var(--readaria-accent-soft);
  display: grid;
  place-items: center;
  font-size: 16px;
  flex-shrink: 0;
}

.ds-tile-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.ds-tile-copy strong {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--readaria-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ds-tile-copy small {
  font-size: 11px;
  color: var(--readaria-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
