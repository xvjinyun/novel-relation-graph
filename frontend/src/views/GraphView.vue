<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import GraphCanvas from '../components/GraphCanvas.vue'
import StatePanel from '../components/StatePanel.vue'
import { fetchGraph } from '../api'
import {
  filterEdgesByWeight,
  findNode,
  maxEdgeWeight,
  mentionRange,
  toGraphElements
} from '../utils/graph'

const route = useRoute()
const workId = route.params.workId

const graph = ref({ nodes: [], edges: [], truncated: false })
const status = ref('loading')
const errorMessage = ref('')
const minWeight = ref(0)
const selectedId = ref('')
const renderMs = ref(0)
const graphRef = ref(null)

const elements = computed(() => toGraphElements(graph.value))
const weightMax = computed(() => maxEdgeWeight(elements.value.edges))
const visibleEdgeCount = computed(
  () => filterEdgesByWeight(elements.value.edges, minWeight.value).length
)
const selectedNode = computed(() => findNode(elements.value.nodes, selectedId.value))
const sizeRange = computed(() => mentionRange(elements.value.nodes))

async function load() {
  status.value = 'loading'
  errorMessage.value = ''
  selectedId.value = ''
  try {
    const data = await fetchGraph(workId)
    graph.value = data
    const hasNodes = (data.nodes || []).length > 0
    const hasEdges = (data.edges || []).length > 0
    status.value = hasNodes && hasEdges ? 'ready' : 'empty'
  } catch (error) {
    errorMessage.value = error.message
    status.value = 'error'
  }
}

/**
 * 拖动滑块只调整本地可见性：不重新请求接口、不重新布局，页面不闪烁。
 */
watch(minWeight, (value) => {
  graphRef.value?.setMinWeight(value)
})

function onSelect(id) {
  selectedId.value = String(id)
}

function onRendered(ms) {
  renderMs.value = Math.round(ms)
}

load()
</script>

<template>
  <div>
    <div class="page-title">
      <h2>人物关系图谱</h2>
      <span class="muted">
        作品 #{{ workId }} · {{ graph.nodes.length }} 个节点 / {{ graph.edges.length }} 条关系
      </span>
      <el-button size="small" @click="load">刷新</el-button>
    </div>

    <StatePanel v-if="status === 'error'" status="error" :message="errorMessage" @retry="load" />

    <StatePanel v-else-if="status === 'empty'" status="empty" title="该作品还没有关系数据">
      请先在后台完成该作品的采集与分析，关系数据生成后即可在此查看。
      <div class="empty-actions">
        <RouterLink to="/">
          <el-button size="small">返回作品库</el-button>
        </RouterLink>
      </div>
    </StatePanel>

    <StatePanel v-else-if="status === 'loading'" status="loading" />

    <template v-else>
      <div class="panel toolbar">
        <span class="slider-label">关系权重 ≥ {{ minWeight }}</span>
        <el-slider
          v-model="minWeight"
          class="weight-slider"
          :min="0"
          :max="weightMax"
          :step="1"
          data-test="weight-slider"
        />
        <span class="muted" data-test="edge-count">
          显示 {{ visibleEdgeCount }} / {{ elements.edges.length }} 条
        </span>
        <span v-if="renderMs" class="muted" data-test="render-ms">首屏渲染 {{ renderMs }} ms</span>
      </div>

      <el-alert
        v-if="graph.truncated"
        type="warning"
        show-icon
        :closable="false"
        title="节点数超出上限，已按人物频次截断显示"
        class="truncate-alert"
      />

      <GraphCanvas
        ref="graphRef"
        :nodes="elements.nodes"
        :edges="elements.edges"
        :selected-id="selectedId"
        @select="onSelect"
        @rendered="onRendered"
      />

      <div class="panel detail-panel" data-test="node-detail">
        <template v-if="selectedNode">
          <div class="detail-head">
            <strong data-test="node-name">{{ selectedNode.label }}</strong>
            <el-tag size="small">总频次 {{ selectedNode.mentionCount }}</el-tag>
          </div>
          <p v-if="selectedNode.aliasList.length" class="muted">
            别名：{{ selectedNode.aliasList.join('、') }}
          </p>
          <p class="muted">
            节点大小范围 {{ sizeRange.min }}–{{ sizeRange.max }} 次频次映射为 24–56 px
          </p>
          <RouterLink
            :to="`/works/${workId}/characters/${selectedNode.id}`"
            data-test="open-character"
          >
            <el-button type="primary" size="small">查看人物详情</el-button>
          </RouterLink>
        </template>
        <span v-else class="muted">点击图中节点查看人物名称与总频次</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.weight-slider {
  width: 320px;
  max-width: 60%;
}

.slider-label {
  font-size: 13px;
}

.detail-panel {
  margin-top: 16px;
}

.detail-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 16px;
}

.detail-panel p {
  margin: 4px 0 0;
  font-size: 13px;
}

.truncate-alert {
  margin-bottom: 12px;
}

.empty-actions {
  margin-top: 12px;
}
</style>
