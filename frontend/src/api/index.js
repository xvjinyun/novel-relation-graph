import { request } from './client'
import {
  mockGetCharacter,
  mockGetChapter,
  mockGetCharacterBio,
  mockGetGraph,
  mockGetSentiment,
  mockAskQuestion,
  mockListWorks,
  mockSummarizeChapter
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

/** 生成章节摘要（结果在后端入库缓存，重复调用不会再次计费）。 */
export function requestChapterSummary(workId, chapterNo, { refresh = false } = {}) {
  if (USE_MOCK) {
    return mockSummarizeChapter(workId, chapterNo)
  }
  return request({
    url: `/works/${workId}/chapters/${chapterNo}/summary`,
    method: 'post',
    data: { refresh }
  })
}

/** 生成人物小传。 */
export function requestCharacterBio(workId, characterId, { refresh = false } = {}) {
  if (USE_MOCK) {
    return mockGetCharacterBio(workId, characterId)
  }
  return request({
    url: `/works/${workId}/characters/${characterId}/bio`,
    params: { refresh }
  })
}

/** RAG 问答：返回答案与可溯源证据列表。 */
export function askQuestion(workId, question, { topK = 4 } = {}) {
  if (USE_MOCK) {
    return mockAskQuestion(workId, question)
  }
  return request({
    url: `/works/${workId}/qa`,
    method: 'post',
    data: { question, top_k: topK }
  })
}
