import { request } from './client'
import {
  mockGetCharacter,
  mockGetChapter,
  mockGetGraph,
  mockGetSentiment,
  mockListWorks
} from './mock'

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

export function fetchCharacter(workId, characterId) {
  return USE_MOCK
    ? mockGetCharacter(workId, characterId)
    : request({ url: `/works/${workId}/characters/${characterId}` })
}

export function fetchChapter(workId, chapterNo) {
  return USE_MOCK
    ? mockGetChapter(workId, chapterNo)
    : request({ url: `/works/${workId}/chapters/${chapterNo}` })
}

export function fetchSentiment(workId) {
  return USE_MOCK
    ? mockGetSentiment(workId)
    : request({ url: `/works/${workId}/sentiment` })
}
