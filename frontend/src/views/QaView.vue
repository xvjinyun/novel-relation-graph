<script setup>
import { computed, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import StatePanel from '../components/StatePanel.vue'
import { askQuestion } from '../api'

const route = useRoute()
const router = useRouter()
const workId = route.params.workId

const MAX_LENGTH = 300
const question = ref('')
const result = ref(null)
const loading = ref(false)
const errorMessage = ref('')
const validationMessage = ref('')

const citedIndexes = computed(() => new Set(result.value?.citations || []))
const answerParagraphs = computed(() => {
  const text = result.value?.answer || ''
  return text.split(/\n+/).filter(Boolean)
})

async function submit() {
  validationMessage.value = ''
  errorMessage.value = ''
  const trimmed = question.value.trim()
  if (!trimmed) {
    validationMessage.value = '请输入问题后再提交'
    return
  }
  if (trimmed.length > MAX_LENGTH) {
    validationMessage.value = `问题过长（上限 ${MAX_LENGTH} 字），请精简后再试`
    return
  }
  loading.value = true
  result.value = null
  try {
    result.value = await askQuestion(workId, trimmed, { topK: 4 })
  } catch (error) {
    errorMessage.value = error.message
  } finally {
    loading.value = false
  }
}

function openChapter(chapterNo) {
  router.push(`/works/${workId}/chapters/${chapterNo}`)
}

function useExample() {
  question.value = '宝玉和黛玉第一次见面是在第几回？'
}
</script>

<template>
  <div>
    <div class="page-title">
      <h2>智能问答</h2>
      <span class="muted">基于原文证据作答，答案可溯源到章节</span>
      <RouterLink :to="`/works/${workId}/graph`" class="back-link">← 返回图谱</RouterLink>
    </div>

    <div class="panel">
      <el-input
        v-model="question"
        type="textarea"
        :rows="3"
        :maxlength="MAX_LENGTH"
        show-word-limit
        placeholder="例如：宝玉和黛玉第一次见面是在第几回？"
        data-test="qa-input"
      />
      <div class="qa-actions">
        <el-button type="primary" :loading="loading" data-test="qa-submit" @click="submit">
          提问
        </el-button>
        <el-button size="small" data-test="qa-example" @click="useExample">填入示例问题</el-button>
        <span class="muted hint">问题在原文中找不到依据时，会明确告知而不是猜测</span>
      </div>
    </div>

    <el-alert
      v-if="validationMessage"
      class="qa-alert"
      type="warning"
      show-icon
      :closable="false"
      :title="validationMessage"
      data-test="qa-validation"
    />

    <el-alert
      v-if="errorMessage"
      class="qa-alert"
      type="error"
      show-icon
      :closable="false"
      :title="errorMessage"
      data-test="qa-error"
    />

    <StatePanel v-if="loading" status="loading" title="正在检索原文并生成答案…" />

    <template v-if="result && !loading">
      <el-alert
        v-if="result.degraded"
        class="qa-alert"
        type="warning"
        show-icon
        :closable="false"
        title="检索服务已降级为数据库关键词检索，结果可能不如全文检索精确"
      />

      <div class="panel answer-panel" data-test="qa-answer">
        <div class="answer-head">
          <h3 class="panel-title">答案</h3>
          <el-tag v-if="result.found" size="small" type="success">已找到依据</el-tag>
          <el-tag v-else size="small" type="info">未找到依据</el-tag>
          <el-tag v-if="result.cached" size="small" type="warning" data-test="qa-cached">
            缓存命中
          </el-tag>
          <el-tag v-if="result.model" size="small" type="info">{{ result.model }}</el-tag>
        </div>
        <p v-for="(item, index) in answerParagraphs" :key="index" class="answer-text">
          {{ item }}
        </p>
      </div>

      <div class="panel">
        <h3 class="panel-title">原文证据（点击可跳转章节）</h3>
        <StatePanel
          v-if="!result.evidence.length"
          status="empty"
          title="没有检索到相关原文"
          message="可以换一种问法，或补充人物、章节等关键词。"
        />
        <ul v-else class="evidence-list" data-test="qa-evidence">
          <li
            v-for="(item, index) in result.evidence"
            :key="item.chapter_no"
            class="evidence-item"
            @click="openChapter(item.chapter_no)"
          >
            <div class="evidence-head">
              <strong>第 {{ item.chapter_no }} 章</strong>
              <span class="muted">{{ item.chapter_title }}</span>
              <el-tag v-if="citedIndexes.has(index + 1)" size="small" type="success">
                已被答案引用 [E{{ index + 1 }}]
              </el-tag>
              <span class="muted score">匹配度 {{ item.score }}</span>
            </div>
            <p class="evidence-snippet">{{ item.snippet }}</p>
          </li>
        </ul>
      </div>
    </template>
  </div>
</template>

<style scoped>
.qa-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
}

.hint {
  font-size: 12px;
}

.qa-alert {
  margin-top: 12px;
}

.panel-title {
  margin: 0;
  font-size: 15px;
}

.answer-panel {
  margin-top: 16px;
}

.answer-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.answer-text {
  margin: 0 0 8px;
  font-size: 14px;
  line-height: 1.85;
  color: #374151;
}

.evidence-list {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.evidence-item {
  padding: 10px 8px;
  border-bottom: 1px dashed var(--app-border);
  cursor: pointer;
}

.evidence-item:last-child {
  border-bottom: none;
}

.evidence-item:hover {
  background: #f7f9fc;
}

.evidence-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 13px;
}

.score {
  margin-left: auto;
}

.evidence-snippet {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--app-text-muted);
}

.back-link {
  font-size: 13px;
  color: var(--app-brand);
  text-decoration: none;
}
</style>
