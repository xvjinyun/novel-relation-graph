<script setup>
import { computed, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import StatePanel from '../components/StatePanel.vue'
import { fetchChapter } from '../api'

const route = useRoute()
const router = useRouter()
const workId = route.params.workId

const chapter = ref(null)
const status = ref('loading')
const errorMessage = ref('')

const paragraphs = computed(() => {
  const content = chapter.value?.content || ''
  return content
    .split(/\n+/)
    .map((item) => item.trim())
    .filter(Boolean)
})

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

async function load() {
  status.value = 'loading'
  errorMessage.value = ''
  try {
    chapter.value = await fetchChapter(workId, route.params.chapterNo)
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
  const next = Number(route.params.chapterNo) + offset
  if (next < 1) {
    return
  }
  router.push(`/works/${workId}/chapters/${next}`)
}

load()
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
          <el-tag size="small" :type="sentimentTone.type" data-test="chapter-sentiment">
            {{ sentimentTone.label }}
          </el-tag>
        </div>
        <div class="chapter-body" data-test="chapter-content">
          <p v-for="(item, index) in paragraphs" :key="index">{{ item }}</p>
          <p v-if="!paragraphs.length" class="muted">本章暂无正文内容。</p>
        </div>
        <div class="chapter-actions">
          <el-button size="small" :disabled="Number(chapter.chapter_no) <= 1" @click="goChapter(-1)">
            上一章
          </el-button>
          <el-button size="small" @click="goChapter(1)">下一章</el-button>
        </div>
      </div>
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

.back-link {
  font-size: 13px;
  color: var(--app-brand);
  text-decoration: none;
}
</style>
