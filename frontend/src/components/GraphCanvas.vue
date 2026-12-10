<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import G6 from '@antv/g6'
import { applyRadialPositions } from '../utils/graph'

const props = defineProps({
  nodes: { type: Array, default: () => [] },
  edges: { type: Array, default: () => [] },
  selectedId: { type: [String, Number], default: '' }
})

const emit = defineEmits(['select', 'rendered'])

const container = ref(null)
let graph = null

const COLORS = {
  node: '#33507a',
  nodeSelected: '#d64545',
  label: '#1f2937',
  edge: '#9aabc3'
}

function buildEdges() {
  const maxWeight = props.edges.reduce((max, edge) => Math.max(max, edge.weight || 0), 0)
  return props.edges.map((edge) => ({
    ...edge,
    style: {
      stroke: COLORS.edge,
      opacity: 0.75,
      lineWidth: maxWeight > 0 ? 1 + (edge.weight / maxWeight) * 3 : 1
    }
  }))
}

function createGraph() {
  if (!container.value) {
    return
  }
  const width = container.value.clientWidth || 900
  const height = container.value.clientHeight || 520

  graph = new G6.Graph({
    container: container.value,
    width,
    height,
    fitView: true,
    fitViewPadding: 24,
    animate: false,
    layout: {
      type: 'force',
      // 力导向在预置的环形坐标上收敛，避免首帧 fitView 失准导致节点落在画布外
      preventOverlap: true,
      nodeSize: 44,
      linkDistance: 110,
      // nodeStrength / edgeStrength 直接透传给 d3-force：边强度取 0~1，超出会数值爆炸
      nodeStrength: -60,
      edgeStrength: 0.6,
      collideStrength: 0.9
    },
    defaultNode: {
      type: 'circle',
      style: {
        fill: COLORS.node,
        stroke: '#ffffff',
        lineWidth: 2,
        cursor: 'pointer'
      },
      labelCfg: {
        position: 'bottom',
        style: { fill: COLORS.label, fontSize: 12, fontWeight: 500 }
      }
    },
    defaultEdge: {
      type: 'line',
      style: { stroke: COLORS.edge, endArrow: false }
    },
    modes: {
      default: ['drag-canvas', 'zoom-canvas', 'drag-node']
    }
  })

  graph.on('node:click', (event) => {
    emit('select', event.item.getModel().id)
  })
  graph.on('afterrender', () => {
    emit('rendered', performance.now() - renderStartedAt)
  })
}

let renderStartedAt = 0

function renderData() {
  if (!graph || graph.get('destroyed')) {
    return
  }
  const width = container.value?.clientWidth || 900
  const height = container.value?.clientHeight || 520
  renderStartedAt = performance.now()
  const radius = Math.max(160, Math.min(width, height) / 2 - 80)
  const nodes = applyRadialPositions(props.nodes, radius)
  graph.data({ nodes, edges: buildEdges() })
  graph.render()
  scheduleFit()
}

/** 力导向布局在 render 之后还会迭代若干帧，分几个时间点重新 fitView，确保节点落在可视区。 */
let fitTimers = []
function scheduleFit() {
  fitTimers.forEach((timer) => clearTimeout(timer))
  fitTimers = [80, 260, 600, 1100, 1700].map((delay) =>
    setTimeout(() => {
      if (graph && !graph.get('destroyed')) {
        graph.fitView(40)
      }
    }, delay)
  )
}

/** 按权重过滤：只切换边的可见性，不重排、不重新请求接口。 */
function setMinWeight(minWeight) {
  if (!graph || graph.get('destroyed')) {
    return
  }
  const threshold = Number(minWeight) || 0
  graph.getEdges().forEach((edge) => {
    const weight = edge.getModel().weight || 0
    if (weight >= threshold) {
      graph.showItem(edge)
    } else {
      graph.hideItem(edge)
    }
  })
}

function highlight(id) {
  if (!graph || graph.get('destroyed')) {
    return
  }
  graph.getNodes().forEach((node) => {
    const isSelected = String(node.getModel().id) === String(id)
    graph.setItemState(node, 'selected', isSelected)
    node.update({
      style: { fill: isSelected ? COLORS.nodeSelected : COLORS.node },
      size: isSelected ? (node.getModel().size || 30) + 6 : node.getModel().size
    })
  })
}

onMounted(() => {
  createGraph()
  renderData()
})

onBeforeUnmount(() => {
  fitTimers.forEach((timer) => clearTimeout(timer))
  fitTimers = []
  if (graph && !graph.get('destroyed')) {
    graph.destroy()
  }
  graph = null
})

watch(
  () => props.nodes,
  () => renderData(),
  { deep: true }
)

watch(
  () => props.edges,
  () => renderData(),
  { deep: true }
)

watch(
  () => props.selectedId,
  (value) => highlight(value)
)

defineExpose({ setMinWeight, highlight })
</script>

<template>
  <div ref="container" class="graph-canvas" data-test="graph-canvas"></div>
</template>

<style scoped>
.graph-canvas {
  position: relative;
  width: 100%;
  height: 520px;
  background: #fff;
  border: 1px solid var(--app-border);
  border-radius: 10px;
  overflow: hidden;
}
</style>
