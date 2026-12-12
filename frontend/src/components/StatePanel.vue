<script setup>
import { computed } from 'vue'

const props = defineProps({
  status: { type: String, default: 'loading' }, // loading | error | empty | notfound | pending
  title: { type: String, default: '' },
  message: { type: String, default: '' },
  retryText: { type: String, default: '重试' }
})

defineEmits(['retry'])

const DEFAULT_TITLES = {
  loading: '加载中…',
  error: '加载失败',
  empty: '暂无数据',
  notfound: '资源不存在',
  pending: '处理中…'
}

const resolvedTitle = computed(() => props.title || DEFAULT_TITLES[props.status] || '')
</script>

<template>
  <div class="state-panel" :class="`state-${status}`" role="status" data-test="state-panel">
    <strong class="state-title">{{ resolvedTitle }}</strong>
    <p v-if="message" class="state-message">{{ message }}</p>
    <slot />
    <el-button
      v-if="status === 'error'"
      type="primary"
      size="small"
      data-test="state-retry"
      @click="$emit('retry')"
    >
      {{ retryText }}
    </el-button>
  </div>
</template>

<style scoped>
.state-panel {
  background: #fff;
  border: 1px solid var(--app-border);
  border-radius: 10px;
  padding: 28px 20px;
  text-align: center;
}

.state-title {
  display: block;
  font-size: 15px;
  margin-bottom: 6px;
}

.state-message {
  margin: 0 0 12px;
  color: var(--app-text-muted);
  font-size: 13px;
  white-space: pre-wrap;
}

.state-error .state-title {
  color: var(--app-positive);
}
</style>
