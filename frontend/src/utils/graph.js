/**
 * 图谱数据换算（纯函数，便于单测）。
 * 节点规模按人物总频次线性映射到 24~56 px，避免 100 节点时全图不可读。
 */

export const MIN_NODE_SIZE = 24
export const MAX_NODE_SIZE = 56

export function mentionRange(nodes = []) {
  const counts = nodes.map((node) => Number(node.mention_count ?? node.mentionCount ?? 0))
  if (!counts.length) {
    return { min: 0, max: 0 }
  }
  return { min: Math.min(...counts), max: Math.max(...counts) }
}

export function computeNodeSize(mentionCount, range) {
  const count = Number(mentionCount) || 0
  const { min, max } = range
  if (max <= min) {
    return Math.round((MIN_NODE_SIZE + MAX_NODE_SIZE) / 2)
  }
  const ratio = (count - min) / (max - min)
  return Math.round(MIN_NODE_SIZE + ratio * (MAX_NODE_SIZE - MIN_NODE_SIZE))
}

export function maxEdgeWeight(edges = []) {
  return edges.reduce((max, edge) => Math.max(max, Number(edge.weight) || 0), 0)
}

export function filterEdgesByWeight(edges = [], minWeight = 0) {
  const threshold = Number(minWeight) || 0
  return edges.filter((edge) => (Number(edge.weight) || 0) >= threshold)
}

/**
 * 转成 AntV G6 v4 需要的 { nodes, edges } 结构。
 * id 统一为字符串，边以 `source-target` 生成稳定 id，便于按 id 查回原始权重。
 */
export function toGraphElements(graph = {}) {
  const rawNodes = graph.nodes || []
  const rawEdges = graph.edges || []
  const range = mentionRange(rawNodes)
  const nodeIds = new Set()

  const nodes = rawNodes.map((node) => {
    const id = String(node.id)
    nodeIds.add(id)
    return {
      id,
      label: node.name,
      size: computeNodeSize(node.mention_count, range),
      mentionCount: Number(node.mention_count) || 0,
      aliasList: node.alias_list || []
    }
  })

  const edges = rawEdges
    .filter((edge) => nodeIds.has(String(edge.source)) && nodeIds.has(String(edge.target)))
    .map((edge) => ({
      id: `${edge.source}-${edge.target}`,
      source: String(edge.source),
      target: String(edge.target),
      weight: Number(edge.weight) || 0,
      normalizedWeight: Number(edge.normalized_weight) || 0
    }))

  return { nodes, edges }
}

export function findNode(nodes = [], id) {
  return nodes.find((node) => String(node.id) === String(id)) || null
}

/**
 * 给节点预置环形初始坐标。
 * 力导向布局若从随机坐标起步，首帧 fitView 会算错可见区域，仿真收敛后节点跑到画布外（表现为白屏）。
 * 先把节点均匀摆在圆上，再让力导向做微调，首屏与 fitView 都稳定。
 */
export function applyRadialPositions(nodes = [], radius = 240, center = { x: 0, y: 0 }) {
  const total = nodes.length
  return nodes.map((node, index) => {
    const angle = (2 * Math.PI * index) / Math.max(total, 1)
    return {
      ...node,
      x: center.x + radius * Math.cos(angle),
      y: center.y + radius * Math.sin(angle)
    }
  })
}
