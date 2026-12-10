<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import StatePanel from '../components/StatePanel.vue'
import { fetchWorks } from '../api'

const works = ref([])
const status = ref('loading')
const errorMessage = ref('')

async function load() {
  status.value = 'loading'
  errorMessage.value = ''
  try {
    const data = await fetchWorks()
    works.value = data
    status.value = data.length ? 'ready' : 'empty'
  } catch (error) {
    errorMessage.value = error.message
    status.value = 'error'
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-title">
      <h2>作品库</h2>
      <span class="muted">已入库作品与图谱数据概况</span>
    </div>

    <StatePanel v-if="status !== 'ready'" :status="status" :message="errorMessage" @retry="load" />

    <div v-else class="work-grid" data-test="work-list">
      <article v-for="work in works" :key="work.id" class="panel work-card">
        <h3>{{ work.title }}</h3>
        <p class="muted">{{ work.author || '作者未知' }}</p>
        <ul class="work-stats">
          <li>章节 {{ work.chapter_count }}</li>
          <li>人物 {{ work.character_count }}</li>
          <li>关系 {{ work.relation_count }}</li>
        </ul>
        <el-tag v-if="work.sentiment_ready" type="success" size="small">情感数据就绪</el-tag>
        <el-tag v-else type="warning" size="small">情感数据待完成</el-tag>
        <div class="work-actions">
          <RouterLink :to="`/works/${work.id}/graph`">
            <el-button type="primary" size="small" data-test="open-graph">人物关系图谱</el-button>
          </RouterLink>
          <RouterLink :to="`/works/${work.id}/sentiment`">
            <el-button size="small" data-test="open-sentiment">情感曲线</el-button>
          </RouterLink>
          <RouterLink :to="`/works/${work.id}/qa`">
            <el-button size="small" data-test="open-qa">智能问答</el-button>
          </RouterLink>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.work-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}

.work-card h3 {
  margin: 0 0 4px;
  font-size: 16px;
}

.work-card p {
  margin: 0 0 10px;
  font-size: 13px;
}

.work-stats {
  display: flex;
  gap: 14px;
  padding: 0;
  margin: 0 0 10px;
  list-style: none;
  font-size: 13px;
  color: var(--app-text-muted);
}

.work-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

a {
  text-decoration: none;
}
</style>
