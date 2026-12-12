<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AiTextCard from '../components/AiTextCard.vue'
import StatePanel from '../components/StatePanel.vue'
import { fetchChapter, requestChapterSummary } from '../api'

const route = useRoute()
const router = useRouter()
// 路由参数必须走 computed：/chapters/3 → /chapters/4 是同一条路由记录，
// 组件会被复用、setup 不会重跑，写死 const 会导致「上一章 / 下一章」点了正文不更新。
const workId = computed(() => route.params.workId)
const currentNo = computed(() => Number(route.params.chapterNo) || 0)

const chapter = ref(null)
const status = ref('loading')
const errorMessage = ref('')

const aiText = ref('')
const aiCached = ref(false)
const aiModel = ref('')
const aiError = ref('')
const aiLoading = ref(false)

const paragraphs = computed(() => {
  const content = chapter.value?.content || ''
  return content
    .split(/\n+/)
    .map((item) => item.trim())
    .filter(Boolean)
})

// 全书章节总数由后端给出；缺字段时按 0 处理，按钮一律禁用，避免点到不存在的章节
const totalChapters = computed(() => Number(chapter.value?.total_chapters) || 0)
const hasPrev = computed(() => currentNo.value > 1)
const hasNext = computed(() => totalChapters.value > 0 && currentNo.value < totalChapters.value)

const sentimentTone = computed(() => {
  const score = chapter.value?.sentiment?.score
  if (typeof score !== 'number') {
    return { label: '情感值待计算', type: 'info' }
  }
  if (score > 0) {
    return { label: `情感得分 ${score.toFixed(3)}（偏正面）`, type: 'danger' }
  }
  if (score < 0) {
    return { label: `情感得分 ${score.toFixed(3)}（偏负面）`, type: 'success' }
  }
  return { label: `情感得分 ${score.toFixed(3)}（中性）`, type: 'info' }
})

async function generateSummary(refresh = false) {
  aiLoading.value = true
  aiError.value = ''
  try {
    const data = await requestChapterSummary(workId.value, String(currentNo.value), { refresh })
    aiText.value = data.summary || ''
    aiCached.value = Boolean(data.cached)
    aiModel.value = data.model || ''
  } catch (error) {
    aiError.value = error.message
  } finally {
    aiLoading.value = false
  }
}

function resetAi() {
  aiText.value = ''
  aiCached.value = false
  aiModel.value = ''
  aiError.value = ''
  aiLoading.value = false
}

async function load() {
  status.value = 'loading'
  errorMessage.value = ''
  chapter.value = null
  resetAi()
  try {
    chapter.value = await fetchChapter(workId.value, String(currentNo.value))
    status.value = 'ready'
  } catch (error) {
    chapter.value = null
    if (error.status === 404) {
      status.value = 'notfound'
    } else {
      errorMessage.value = error.message
      status.value = 'error'
    }
  }
}

function goChapter(offset) {
  const next = currentNo.value + offset
  // 上界必须用 total_chapters 拦：原来只判了 < 1，最后一章再点「下一章」会跳进 404
  if (next < 1 || (totalChapters.value > 0 && next > totalChapters.value)) {
    return
  }
  router.push(`/works/${workId.value}/chapters/${next}`)
}

watch(() => [route.params.workId, route.params.chapterNo], load, { immediate: true })
</script>

<template>
  <div>
    <div class="page-title">
      <h2>章节正文</h2>
      <RouterLink :to="`/works/${workId}/graph`" class="back-link">← 返回图谱</RouterLink>
    </div>

    <StatePanel v-if="status === 'loading'" status="loading" />

    <StatePanel
      v-else-if="status === 'notfound'"
      status="notfound"
      title="资源不存在"
      message="该章节不存在，可能已被删除或编号有误。"
    />

    <StatePanel v-else-if="status === 'error'" status="error" :message="errorMessage" @retry="load" />

    <template v-else>
      <div class="panel">
        <div class="chapter-head">
          <strong data-test="chapter-title">
            {{ chapter.title || `第 ${chapter.chapter_no} 章` }}
          </strong>
          <span v-if="totalChapters" class="muted" data-test="chapter-progress">
            第 {{ chapter.chapter_no }} / {{ totalChapters }} 章
          </span>
          <el-tag size="small" :type="sentimentTone.type" data-test="chapter-sentiment">
            {{ sentimentTone.label }}
          </el-tag>
        </div>
        <div class="chapter-body" data-test="chapter-content">
          <p v-for="(item, index) in paragraphs" :key="index">{{ item }}</p>
          <p v-if="!paragraphs.length" class="muted">本章暂无正文内容。</p>
        </div>
        <div class="chapter-actions">
          <!-- 章节摘要：由用户显式触发，避免每打开一章就产生一次调用费用 -->
          <el-button
            size="small"
            :disabled="!hasPrev"
            data-test="prev-chapter"
            @click="goChapter(-1)"
          >
            上一章
          </el-button>
          <el-button
            size="small"
            :disabled="!hasNext"
            data-test="next-chapter"
            @click="goChapter(1)"
          >
            下一章
          </el-button>
          <span v-if="!hasNext && totalChapters" class="muted chapter-end">已是最后一章</span>
        </div>
      </div>

      <AiTextCard
        heading="章节摘要"
        hint="点击生成后由大模型概括本章要点；同一章节重复生成会命中缓存，不重复计费。"
        :text="aiText"
        :cached="aiCached"
        :model="aiModel"
        :loading="aiLoading"
        :error="aiError"
        generate-text="生成摘要"
        @generate="generateSummary(false)"
        @refresh="generateSummary(true)"
      />
    </template>
  </div>
</template>

<style scoped>
.chapter-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  font-size: 16px;
}

.chapter-body {
  font-size: 15px;
  line-height: 1.9;
  color: #374151;
}

.chapter-body p {
  margin: 0 0 10px;
  text-indent: 2em;
}

.chapter-actions {
  display: flex;
  gap: 8px;
  margin-top: 16px;
}

.chapter-end {
  align-self: center;
  font-size: 12px;
}

.back-link {
  font-size: 13px;
  color: var(--app-brand);
  text-decoration: none;
}
</style>
