<script setup>
defineProps({
  variant: {
    type: String,
    default: 'default', // 'default' | 'hero' | 'compact'
  },
  padding: {
    type: String,
    default: 'default', // 'default' | 'compact' | 'none'
  },
  as: {
    type: String,
    default: 'section',
  },
})
</script>

<template>
  <component
    :is="as"
    class="ds-card"
    :class="[`ds-card--${variant}`, `ds-card--pad-${padding}`]"
  >
    <slot />
  </component>
</template>

<style scoped>
.ds-card {
  border: 1px solid var(--readaria-border);
  border-radius: var(--radius-lg, 22px);
  background: var(--readaria-surface);
  box-shadow: var(--readaria-card-shadow);
  min-width: 0;
  overflow: hidden;
  isolation: isolate;
}

.ds-card--hero {
  background: linear-gradient(155deg, var(--readaria-accent-soft) 0%, var(--readaria-surface) 58%);
}

.ds-card--pad-default {
  padding: var(--space-4, 16px);
}

.ds-card--pad-compact,
.ds-card--compact {
  padding: var(--space-3, 12px) var(--space-4, 16px);
}

.ds-card--pad-none {
  padding: 0;
}
</style>
