import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../src/api', () => ({
  fetchChapter: vi.fn(),
  fetchCharacter: vi.fn(),
  fetchGraph: vi.fn(),
  fetchWorks: vi.fn()
}))

const { fetchChapter } = await import('../../src/api')
const ChapterView = (await import('../../src/views/ChapterView.vue')).default

const CHAPTER = {
  work_id: 1,
  chapter_no: 3,
  title: '第三回 林黛玉初进荣国府',
  content: '黛玉入荣国府，拜见外祖母贾母。\n宝玉初见黛玉，惊为故人。',
  sentiment: { score: 0.32, status: 'ok' }
}

async function mountView(chapterNo = 3) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/works/:workId/graph', component: { template: '<div />' } },
      { path: '/works/:workId/chapters/:chapterNo', component: ChapterView }
    ]
  })
  router.push(`/works/1/chapters/${chapterNo}`)
  await router.isReady()
  const wrapper = mount(ChapterView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  fetchChapter.mockReset()
})

describe('章节正文页', () => {
  it('展示章节标题、分段正文与情感提示', async () => {
    fetchChapter.mockResolvedValue(CHAPTER)
    const { wrapper } = await mountView()

    expect(wrapper.find('[data-test="chapter-title"]').text()).toContain('第三回')
    expect(wrapper.findAll('[data-test="chapter-content"] p')).toHaveLength(2)
    expect(wrapper.find('[data-test="chapter-sentiment"]').text()).toContain('偏正面')
  })

  it('负情感章节展示偏负面提示', async () => {
    fetchChapter.mockResolvedValue({
      ...CHAPTER,
      sentiment: { score: -0.4, status: 'ok' }
    })
    const { wrapper } = await mountView()
    expect(wrapper.find('[data-test="chapter-sentiment"]').text()).toContain('偏负面')
  })

  it('章节不存在时展示资源不存在', async () => {
    const { ApiError } = await import('../../src/api/client')
    fetchChapter.mockRejectedValue(new ApiError('章节不存在', { status: 404 }))
    const { wrapper } = await mountView(99)
    expect(wrapper.text()).toContain('资源不存在')
  })
})
