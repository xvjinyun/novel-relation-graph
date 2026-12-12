<script setup>
import { computed, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import BaseChart from '../components/BaseChart.vue'
import StatePanel from '../components/StatePanel.vue'
import { fetchSentiment } from '../api'
import { buildSentimentOption } from '../utils/chart'

const route = useRoute()
const router = useRouter()
const workId = route.params.workId

const sentiment = ref({ points: [], total_chapters: 0, pending: false })
const status = ref('loading')
const errorMessage = ref('')

const chartOption = computed(() => buildSentimentOption(sentiment.value.points || []))
const readyCount = computed(
  () => (sentiment.value.points || []).filter((point) => point.status !== 'pending').length
)

async function load() {
  status.value = 'loading'
  errorMessage.value = ''
  try {
    const data = await fetchSentiment(workId)
    sentiment.value = data
    const points = data.points || []
    const total = Number(data.total_chapters) || 0
    if (total === 0) {
      // 作品本身没有章节：不是「算得慢」，再等也不会有结果，必须与 pending 区分
      status.value = 'empty'
    } else if (!points.length || points.every((point) => point.status === 'pending')) {
      status.value = 'pending'
    } else {
      status.value = 'ready'
    }
  } catch (error) {
    errorMessage.value = error.message
    status.value = 'error'
  }
}

function openChapter(index) {
  const point = sentiment.value.points[index]
  if (!point) {
    return
  }
  router.push(`/works/${workId}/chapters/${point.chapter_no}`)
}

function toneOf(score) {
  if (score > 0) {
    return '偏正面'
  }
  if (score < 0) {
    return '偏负面'
  }
  return '中性'
}

load()
</script>

<template>
  <div>
    <div class="page-title">
      <h2>情感曲线</h2>
      <span class="muted">作品 #{{ workId }} · 共 {{ sentiment.total_chapters }} 章</span>
      <RouterLink :to="`/works/${workId}/graph`" class="back-link">← 返回图谱</RouterLink>
      <el-button size="small" @click="load">刷新</el-button>
    </div>

    <StatePanel v-if="status === 'loading'" status="loading" />

    <StatePanel
      v-else-if="status === 'error'"
      status="error"
      :message="errorMessage"
      @retry="load"
    />

    <StatePanel
      v-else-if="status === 'pending'"
      status="pending"
      title="情感计算进行中"
      message="该作品的情感值尚未生成完成，完成后刷新本页即可查看曲线。"
    />

    <StatePanel
      v-else-if="status === 'empty'"
      status="empty"
      title="该作品还没有章节"
      message="尚未导入任何章节正文，情感曲线暂不可用；导入章节并完成情感计算后会自动出现。"
    />

    <template v-else>
      <el-alert
        v-if="sentiment.pending"
        type="warning"
        show-icon
        :closable="false"
        class="pending-alert"
        :title="`已完成 ${readyCount} / ${sentiment.total_chapters} 章，其余章节仍在计算`"
      />

      <div class="panel">
        <h3 class="panel-title">全书叙事节奏</h3>
        <p class="muted hint">
          横轴为章节序号，纵轴为情感得分（-1 ~ 1）；红色为正面、绿色为负面，虚线为零轴。点击数据点可跳转到章节正文。
        </p>
        <BaseChart
          :option="chartOption"
          :height="360"
          data-test="sentiment-chart"
          @point-click="openChapter"
        />
      </div>

      <div class="panel">
        <h3 class="panel-title">章节明细</h3>
        <ul class="sentiment-list" data-test="sentiment-list">
          <li v-for="point in sentiment.points" :key="point.chapter_no">
            <span class="chapter-label">
              第 {{ point.chapter_no }} 章
              <span v-if="point.title" class="muted title-text">{{ point.title }}</span>
            </span>
            <span
              class="score"
              :class="{
                positive: point.score > 0,
                negative: point.score < 0
              }"
            >
              {{ point.status === 'pending' ? '计算中' : point.score.toFixed(3) }}
            </span>
            <span class="muted tone">{{ toneOf(point.score) }}</span>
          </li>
        </ul>
      </div>
    </template>
  </div>
</template>

<style scoped>
.panel-title {
  margin: 0 0 6px;
  font-size: 15px;
}

.hint {
  margin: 0 0 8px;
  font-size: 13px;
}

.back-link {
  font-size: 13px;
  color: var(--app-brand);
  text-decoration: none;
}

.pending-alert {
  margin-bottom: 12px;
}

.sentiment-list {
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 280px;
  overflow-y: auto;
}

.sentiment-list li {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 6px 4px;
  border-bottom: 1px dashed var(--app-border);
  font-size: 13px;
}

.chapter-label {
  min-width: 220px;
}

.title-text {
  margin-left: 6px;
}

.score {
  min-width: 70px;
  font-weight: 600;
}

.score.positive {
  color: var(--app-positive);
}

.score.negative {
  color: var(--app-negative);
}

.tone {
  font-size: 12px;
}
</style>
