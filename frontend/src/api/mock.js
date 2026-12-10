import graphData from '../mock/graph.json'
import worksData from '../mock/works.json'

/** 模拟网络延迟，便于验证加载态。 */
function delay(value) {
  return new Promise((resolve) => {
    setTimeout(() => resolve(JSON.parse(JSON.stringify(value))), 60)
  })
}

export function mockListWorks() {
  return delay(worksData)
}

export function mockGetGraph(workId) {
  const data = String(graphData.work_id) === String(workId) ? graphData : null
  return delay(data || { work_id: Number(workId), nodes: [], edges: [], truncated: false })
}
