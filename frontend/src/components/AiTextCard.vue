<script setup>
/**
 * AI 文本卡片（章节摘要 / 人物小传共用）。
 * 只负责展示与触发，不含请求逻辑：调用方决定何时生成、如何降级。
 */
defineProps({
  heading: { type: String, default: 'AI 生成' },
  hint: { type: String, default: '' },
  text: { type: String, default: '' },
  cached: { type: Boolean, default: false },
  model: { type: String, default: '' },
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' },
  generateText: { type: String, default: '生成' }
})

defineEmits(['generate', 'refresh'])
</script>

<template>
  <div class="panel ai-card" data-test="ai-card">
    <div class="ai-head">
      <h3 class="panel-title">{{ heading }}</h3>
      <el-tag v-if="text && cached" size="small" type="success" data-test="ai-cached">命中缓存</el-tag>
      <el-tag v-if="text && model" size="small" type="info">{{ model }}</el-tag>
      <div class="ai-actions">
        <el-button
          v-if="!text"
          type="primary"
          size="small"
          :loading="loading"
          data-test="ai-generate"
          @click="$emit('generate')"
        >
          {{ generateText }}
        </el-button>
        <el-button
          v-else
          size="small"
          :loading="loading"
          data-test="ai-refresh"
          @click="$emit('refresh')"
        >
          重新生成
        </el-button>
      </div>
    </div>

    <p v-if="hint && !text && !error" class="muted hint">{{ hint }}</p>

    <el-alert
      v-if="error"
      type="warning"
      show-icon
      :closable="false"
      :title="error"
      data-test="ai-error"
    />

    <p v-if="text" class="ai-text" data-test="ai-text">{{ text }}</p>
    <p v-else-if="loading" class="muted hint" data-test="ai-loading">正在调用大模型，请稍候…</p>
  </div>
</template>

<style scoped>
.ai-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.panel-title {
  margin: 0;
  font-size: 15px;
}

.ai-actions {
  margin-left: auto;
}

.hint {
  margin: 8px 0 0;
  font-size: 13px;
}

.ai-text {
  margin: 12px 0 0;
  font-size: 14px;
  line-height: 1.8;
  color: #374151;
  white-space: pre-wrap;
}

.ai-card {
  margin-top: 16px;
}
</style>
