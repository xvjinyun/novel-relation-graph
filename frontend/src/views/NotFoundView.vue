<script setup>
import { RouterLink } from 'vue-router'
</script>

<template>
  <div class="panel" data-test="not-found">
    <h2>页面不存在</h2>
    <p class="muted">你访问的地址没有对应的页面，请返回作品库重新进入。</p>
    <RouterLink to="/">
      <el-button type="primary" size="small">返回作品库</el-button>
    </RouterLink>
  </div>
</template>
