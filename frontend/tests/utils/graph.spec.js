import { describe, expect, it } from 'vitest'
import {
  applyRadialPositions,
  computeNodeSize,
  filterEdgesByWeight,
  findNode,
  maxEdgeWeight,
  mentionRange,
  toGraphElements
} from '../../src/utils/graph'

const GRAPH = {
  work_id: 1,
  truncated: false,
  nodes: [
    { id: 1, name: '贾宝玉', mention_count: 42, alias_list: ['宝玉'] },
    { id: 2, name: '林黛玉', mention_count: 38, alias_list: ['黛玉'] },
    { id: 3, name: '薛宝钗', mention_count: 4, alias_list: [] }
  ],
  edges: [
    { source: 1, target: 2, weight: 28, normalized_weight: 1 },
    { source: 1, target: 3, weight: 2, normalized_weight: 0.07 },
    { source: 2, target: 99, weight: 9, normalized_weight: 0.3 }
  ]
}

describe('图谱数据换算', () => {
  it('按频次把节点大小映射到 24~56 px', () => {
    const range = mentionRange(GRAPH.nodes)
    expect(range).toEqual({ min: 4, max: 42 })
    expect(computeNodeSize(4, range)).toBe(24)
    expect(computeNodeSize(42, range)).toBe(56)
    const middle = computeNodeSize(38, range)
    expect(middle).toBeGreaterThan(24)
    expect(middle).toBeLessThan(56)
  })

  it('频次完全相同时使用中等尺寸，不出现除零', () => {
    const range = mentionRange([{ mention_count: 7 }, { mention_count: 7 }])
    expect(computeNodeSize(7, range)).toBe(40)
    expect(computeNodeSize(7, { min: 0, max: 0 })).toBe(40)
  })

  it('转 G6 元素时丢弃悬空边并统一字符串 id', () => {
    const { nodes, edges } = toGraphElements(GRAPH)
    expect(nodes.map((node) => node.id)).toEqual(['1', '2', '3'])
    expect(edges).toHaveLength(2)
    expect(edges[0]).toMatchObject({ id: '1-2', source: '1', target: '2', weight: 28 })
  })

  it('按权重过滤边，阈值等于权重时保留', () => {
    const { edges } = toGraphElements(GRAPH)
    expect(filterEdgesByWeight(edges, 0)).toHaveLength(2)
    expect(filterEdgesByWeight(edges, 2)).toHaveLength(2)
    expect(filterEdgesByWeight(edges, 3)).toHaveLength(1)
    expect(filterEdgesByWeight(edges, 100)).toHaveLength(0)
  })

  it('预置环形坐标，节点均匀分布在圆上', () => {
    const nodes = [{ id: '1' }, { id: '2' }, { id: '3' }, { id: '4' }]
    const positioned = applyRadialPositions(nodes, 100)

    positioned.forEach((node) => {
      expect(Math.hypot(node.x, node.y)).toBeCloseTo(100, 5)
    })
    expect(positioned[0].x).toBeCloseTo(100, 5)
    expect(positioned[2].x).toBeCloseTo(-100, 5)
  })

  it('统计最大权重并支持按 id 查节点', () => {
    const { nodes, edges } = toGraphElements(GRAPH)
    expect(maxEdgeWeight(edges)).toBe(28)
    expect(findNode(nodes, '2').label).toBe('林黛玉')
    expect(findNode(nodes, '404')).toBeNull()
  })
})
