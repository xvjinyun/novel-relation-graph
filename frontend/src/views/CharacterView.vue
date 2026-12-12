<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AiTextCard from '../components/AiTextCard.vue'
import BaseChart from '../components/BaseChart.vue'
import StatePanel from '../components/StatePanel.vue'
import { fetchCharacter, requestCharacterBio } from '../api'
import { buildAppearanceOption } from '../utils/chart'

const route = useRoute()
const router = useRouter()
// 路由参数要随跳转更新：/characters/2 → /characters/1 是同一条路由记录，
// 组件会被复用、setup 不会重跑，用 computed + watch 才能在原地刷新。
const workId = computed(() => route.params.workId)
const characterId = computed(() => route.params.characterId)

const character = ref(null)
const status = ref('loading')
const errorMessage = ref('')

const bioText = ref('')
const bioCached = ref(false)
const bioModel = ref('')
const bioError = ref('')
const bioLoading = ref(false)

const chartOption = computed(() => {
  const data = character.value
  if (!data) {
    return null
  }
  return buildAppearanceOption(data.appearance || [], data.total_chapters || 0)
})

async function load() {
  status.value = 'loading'
  errorMessage.value = ''
  character.value = null // 先清掉上一个人物，避免切换时闪现旧数据
  try {
    character.value = await fetchCharacter(workId.value, characterId.value)
    status.value = 'ready'
  } catch (error) {
    character.value = null
    if (error.status === 404) {
      status.value = 'notfound'
    } else {
      errorMessage.value = error.message
      status.value = 'error'
    }
  }
}

async function generateBio(refresh = false) {
  bioLoading.value = true
  bioError.value = ''
  try {
    const data = await requestCharacterBio(workId.value, String(characterId.value), { refresh })
    bioText.value = data.bio || ''
    bioCached.value = Boolean(data.cached)
    bioModel.value = data.model || ''
  } catch (error) {
    bioError.value = error.message
  } finally {
    bioLoading.value = false
  }
}

function openChapter(index) {
  const chapterNo = index + 1
  router.push(`/works/${workId.value}/chapters/${chapterNo}`)
}

function openRelated(characterId) {
  router.push(`/works/${workId.value}/characters/${characterId}`)
}

watch(() => [route.params.workId, route.params.characterId], load, { immediate: true })
</script>

<template>
  <div>
    <div class="page-title">
      <h2>人物详情</h2>
      <RouterLink :to="`/works/${workId}/graph`" class="back-link">← 返回图谱</RouterLink>
    </div>

    <StatePanel v-if="status === 'loading'" status="loading" />

    <StatePanel
      v-else-if="status === 'notfound'"
      status="notfound"
      title="资源不存在"
      message="该人物不存在或已被删除，请返回图谱重新选择。"
    >
      <RouterLink :to="`/works/${workId}/graph`">
        <el-button size="small">返回图谱</el-button>
      </RouterLink>
    </StatePanel>

    <StatePanel v-else-if="status === 'error'" status="error" :message="errorMessage" @retry="load" />

    <template v-else>
      <div class="panel identity" data-test="character-identity">
        <div class="identity-head">
          <strong data-test="character-name">{{ character.name }}</strong>
          <el-tag size="small" data-test="character-count">
            总频次 {{ character.mention_count }}
          </el-tag>
          <el-tag v-if="character.alias_list.length" size="small" type="info">
            别名：{{ character.alias_list.join('、') }}
          </el-tag>
        </div>
        <p class="muted">共 {{ character.total_chapters }} 章，出场分布见下图</p>
      </div>

      <div class="panel">
        <h3 class="panel-title">出场曲线</h3>
        <p class="muted hint">横轴为章节序号，点击任一数据点可跳转到该章正文</p>
        <BaseChart
          v-if="chartOption"
          :option="chartOption"
          :height="300"
          data-test="appearance-chart"
          @point-click="openChapter"
        />
      </div>

      <div class="panel">
        <h3 class="panel-title">主要关系（按权重降序）</h3>
        <StatePanel
          v-if="!character.relations.length"
          status="empty"
          title="该人物暂无关系数据"
          message="共现关系尚未生成，请稍后重试。"
        />
        <ul v-else class="relation-list" data-test="relation-list">
          <li
            v-for="item in character.relations"
            :key="item.character_id"
            class="relation-item"
            @click="openRelated(item.character_id)"
          >
            <span class="relation-name">{{ item.name }}</span>
            <span class="relation-weight muted">共现 {{ item.weight }} 次</span>
            <el-tag size="small" type="info">{{ (item.normalized_weight || 0).toFixed(2) }}</el-tag>
          </li>
        </ul>
      </div>

      <AiTextCard
        heading="人物小传"
        hint="以人物出场章节与关系数据为上下文，由大模型生成一段简介。"
        :text="bioText"
        :cached="bioCached"
        :model="bioModel"
        :loading="bioLoading"
        :error="bioError"
        generate-text="生成小传"
        @generate="generateBio(false)"
        @refresh="generateBio(true)"
      />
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

.identity-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 18px;
}

.identity p {
  margin: 6px 0 0;
  font-size: 13px;
}

.back-link {
  font-size: 13px;
  color: var(--app-brand);
  text-decoration: none;
}

.relation-list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.relation-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 6px;
  border-bottom: 1px dashed var(--app-border);
  cursor: pointer;
}

.relation-item:last-child {
  border-bottom: none;
}

.relation-item:hover {
  background: #f7f9fc;
}

.relation-name {
  min-width: 120px;
  font-weight: 600;
}

.relation-weight {
  font-size: 13px;
}
</style>
