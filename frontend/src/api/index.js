import { request } from './client'
import { mockListWorks, mockGetGraph } from './mock'

/** 演示兜底：VITE_USE_MOCK=1 时全部走静态 JSON，不依赖后端 / MySQL / ES。 */
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1'

export function fetchWorks() {
  return USE_MOCK ? mockListWorks() : request({ url: '/works' })
}

/**
 * 图谱数据。
 * 注意：权重过滤在前端本地完成（拖动滑块不重新请求接口），因此这里不传 min_weight。
 */
export function fetchGraph(workId, { limit = 200 } = {}) {
  return USE_MOCK
    ? mockGetGraph(workId)
    : request({ url: `/works/${workId}/graph`, params: { limit } })
}

export function fetchGraphByWeight(workId, minWeight, { limit = 200 } = {}) {
  return request({
    url: `/works/${workId}/graph`,
    params: { limit, min_weight: minWeight }
  })
}
