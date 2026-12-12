import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../src/api', () => ({
  fetchChapter: vi.fn(),
  requestChapterSummary: vi.fn(),
  fetchCharacter: vi.fn(),
  fetchGraph: vi.fn(),
  fetchWorks: vi.fn()
}))

const { fetchChapter, requestChapterSummary } = await import('../../src/api')
const ChapterView = (await import('../../src/views/ChapterView.vue')).default

const CHAPTER = {
  work_id: 1,
  chapter_no: 3,
  title: '第三回 林黛玉初进荣国府',
  content: '黛玉入荣国府，拜见外祖母贾母。\n宝玉初见黛玉，惊为故人。',
  sentiment: { score: 0.32, status: 'ok' },
  total_chapters: 6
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
  requestChapterSummary.mockReset()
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

describe('上一章 / 下一章', () => {
  it('点「下一章」后正文更新为新章节，而不是停在原章节', async () => {
    fetchChapter.mockImplementation((workId, chapterNo) =>
      Promise.resolve(
        chapterNo === '4'
          ? {
              work_id: 1,
              chapter_no: 4,
              title: '第四回 薄命女偏逢薄命郎',
              content: '葫芦僧判断葫芦案。',
              sentiment: { score: -0.2, status: 'ok' },
              total_chapters: 6
            }
          : CHAPTER
      )
    )
    const { wrapper, router } = await mountView(3)
    expect(wrapper.find('[data-test="chapter-title"]').text()).toContain('第三回')

    await wrapper.find('[data-test="next-chapter"]').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/works/1/chapters/4')
    expect(fetchChapter).toHaveBeenCalledTimes(2)
    expect(wrapper.find('[data-test="chapter-title"]').text()).toContain('第四回')
    expect(wrapper.find('[data-test="chapter-content"]').text()).toContain('葫芦僧')
  })

  it('最后一章的「下一章」被禁用，不会跳到不存在的章节', async () => {
    fetchChapter.mockResolvedValue({ ...CHAPTER, chapter_no: 6, title: '第六回' })
    const { wrapper, router } = await mountView(6)

    const next = wrapper.find('[data-test="next-chapter"]')
    expect(next.classes()).toContain('is-disabled')
    expect(wrapper.text()).toContain('已是最后一章')

    await next.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/works/1/chapters/6')
  })

  it('第一章的「上一章」被禁用', async () => {
    fetchChapter.mockResolvedValue({ ...CHAPTER, chapter_no: 1, title: '第一回' })
    const { wrapper } = await mountView(1)
    expect(wrapper.find('[data-test="prev-chapter"]').classes()).toContain('is-disabled')
  })
})

describe('章节摘要（AI）', () => {
  it('点击生成后展示摘要文本并标记缓存状态', async () => {
    fetchChapter.mockResolvedValue(CHAPTER)
    requestChapterSummary.mockResolvedValue({
      work_id: 1,
      chapter_no: 3,
      summary: '黛玉初入荣国府，与宝玉初见即生似曾相识之感。',
      cached: true,
      model: 'demo-model'
    })
    const { wrapper } = await mountView()

    await wrapper.find('[data-test="ai-generate"]').trigger('click')
    await flushPromises()

    expect(requestChapterSummary).toHaveBeenCalledWith('1', '3', { refresh: false })
    expect(wrapper.find('[data-test="ai-text"]').text()).toContain('黛玉初入荣国府')
    expect(wrapper.find('[data-test="ai-cached"]').exists()).toBe(true)
  })

  it('未配置大模型时展示友好提示而非报错白屏', async () => {
    const { ApiError } = await import('../../src/api/client')
    fetchChapter.mockResolvedValue(CHAPTER)
    requestChapterSummary.mockRejectedValue(
      new ApiError('大模型尚未配置，请在后端环境变量中设置 LLM_API_KEY 后重试；其余功能不受影响。', {
        status: 503,
        code: 'LLM_NOT_CONFIGURED'
      })
    )
    const { wrapper } = await mountView()

    await wrapper.find('[data-test="ai-generate"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="ai-error"]').text()).toContain('LLM_API_KEY')
    expect(wrapper.find('[data-test="chapter-content"]').exists()).toBe(true)
  })
})
