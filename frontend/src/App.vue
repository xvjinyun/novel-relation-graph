<script setup>
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <header class="app-header">
    <h1>小说人物关系图谱生成器</h1>
    <span class="app-subtitle">软件工程与项目管理 · 第六组</span>
    <RouterLink class="app-nav-link" to="/">作品库</RouterLink>
  </header>
  <main class="app-main">
    <RouterView />
  </main>
</template>

<style scoped>
.app-nav-link {
  margin-left: auto;
  color: #fff;
  font-size: 13px;
  text-decoration: none;
  border: 1px solid rgba(255, 255, 255, 0.45);
  border-radius: 6px;
  padding: 4px 10px;
}

.app-nav-link:hover {
  background: rgba(255, 255, 255, 0.15);
}
</style>
