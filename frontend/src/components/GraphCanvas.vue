<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import G6 from '@antv/g6'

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
      preventOverlap: true,
      nodeSize: 40,
      linkDistance: 130,
      nodeStrength: -160,
      edgeStrength: 90,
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
        style: { fill: COLORS.label, fontSize: 12 }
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
  renderStartedAt = performance.now()
  graph.data({ nodes: props.nodes, edges: buildEdges() })
  graph.render()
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
  width: 100%;
  height: 520px;
  background: #fff;
  border: 1px solid var(--app-border);
  border-radius: 10px;
  overflow: hidden;
}
</style>
