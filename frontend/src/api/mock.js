import aiBio from '../mock/ai-bio.json'
import aiSummary from '../mock/ai-summary.json'
import character1 from '../mock/character-1.json'
import character2 from '../mock/character-2.json'
import chapter1 from '../mock/chapters/1.json'
import chapter2 from '../mock/chapters/2.json'
import chapter3 from '../mock/chapters/3.json'
import chapter4 from '../mock/chapters/4.json'
import chapter5 from '../mock/chapters/5.json'
import chapter6 from '../mock/chapters/6.json'
import graphData from '../mock/graph.json'
import qaData from '../mock/qa.json'
import sentimentData from '../mock/sentiment.json'
import worksData from '../mock/works.json'

const CHARACTERS = [character1, character2]
const CHAPTERS = [chapter1, chapter2, chapter3, chapter4, chapter5, chapter6]

/** 模拟网络延迟，便于验证加载态。 */
function delay(value) {
  return new Promise((resolve) => {
    setTimeout(() => resolve(JSON.parse(JSON.stringify(value))), 60)
  })
}

/** 模拟 404：mock 模式下也要能验证「资源不存在」提示。 */
function notFound(code, message) {
  const error = new Error(message)
  error.status = 404
  error.code = code
  error.isNotFound = true
  return error
}

export function mockListWorks() {
  return delay(worksData)
}

export function mockGetGraph(workId) {
  const data = String(graphData.work_id) === String(workId) ? graphData : null
  return delay(data || { work_id: Number(workId), nodes: [], edges: [], truncated: false })
}

export function mockGetCharacter(workId, characterId) {
  const data = CHARACTERS.find((item) => String(item.id) === String(characterId))
  if (!data) {
    return Promise.reject(notFound('CHARACTER_NOT_FOUND', `人物 ${characterId} 不存在`))
  }
  return delay(data)
}

export function mockGetChapter(workId, chapterNo) {
  const data = CHAPTERS.find((item) => String(item.chapter_no) === String(chapterNo))
  if (!data) {
    return Promise.reject(notFound('CHAPTER_NOT_FOUND', `第 ${chapterNo} 章不存在`))
  }
  // 与后端一致：带上全书章节总数，前端据此刻判断「下一章」是否可点
  return delay({ ...data, total_chapters: CHAPTERS.length })
}

export function mockGetSentiment(workId) {
  const data = String(sentimentData.work_id) === String(workId) ? sentimentData : null
  return delay(data || { work_id: Number(workId), total_chapters: 0, pending: true, points: [] })
}

export function mockSummarizeChapter(workId, chapterNo) {
  return delay({ ...aiSummary, work_id: Number(workId), chapter_no: Number(chapterNo) })
}

export function mockGetCharacterBio(workId, characterId) {
  return delay({ ...aiBio, work_id: Number(workId), character_id: Number(characterId) })
}

export function mockAskQuestion(workId, question) {
  return delay({ ...qaData, work_id: Number(workId), question })
}
