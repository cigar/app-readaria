<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const copy = {
  en: {
    message: 'Demo mode — real AI-generated podcasts and articles.',
    link: 'Self-host Readaria for free.',
  },
  zh: {
    message: '演示模式 — 真实 AI 播客与文章。',
    link: '免费自托管 Readaria。',
  },
}

const route = useRoute()
const text = computed(() => copy[route.query.lang === 'zh' ? 'zh' : 'en'])
</script>

<template>
  <aside class="demo-banner">
    <span>{{ text.message }}</span>
    <a href="https://github.com/Blacksheeppy123/readaria" target="_blank" rel="noopener noreferrer">{{ text.link }}</a>
  </aside>
</template>

<style scoped>
.demo-banner {
  padding: 10px 18px;
  background: var(--readaria-navy);
  color: var(--readaria-paper);
  font-size: 13px;
  line-height: 1.5;
  text-align: center;
  letter-spacing: 0.01em;
}

.demo-banner a {
  color: inherit;
  font-weight: 700;
  text-underline-offset: 3px;
  margin-left: 4px;
}
</style>
