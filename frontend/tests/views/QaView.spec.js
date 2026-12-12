import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../src/api', () => ({
  askQuestion: vi.fn(),
  fetchChapter: vi.fn(),
  fetchCharacter: vi.fn(),
  fetchGraph: vi.fn(),
  fetchSentiment: vi.fn(),
  fetchWorks: vi.fn(),
  requestChapterSummary: vi.fn(),
  requestCharacterBio: vi.fn()
}))

const { askQuestion } = await import('../../src/api')
const QaView = (await import('../../src/views/QaView.vue')).default

const QA_RESULT = {
  work_id: 1,
  question: '宝玉和黛玉第一次见面是在第几回？',
  answer: '宝玉与黛玉第一次相见在第三回，宝玉称曾见过这个妹妹[E1]。',
  found: true,
  source: 'db',
  degraded: false,
  citations: [1],
  evidence: [
    {
      chapter_no: 3,
      chapter_title: '第三回 林黛玉初进荣国府',
      snippet: '……宝玉初见黛玉，言曾见过这个妹妹……',
      score: 4
    }
  ],
  model: 'demo-model'
}

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/works/:workId/graph', component: { template: '<div />' } },
      { path: '/works/:workId/qa', component: QaView },
      { path: '/works/:workId/chapters/:chapterNo', component: { template: '<div />' } }
    ]
  })
  router.push('/works/1/qa')
  await router.isReady()
  const wrapper = mount(QaView, { global: { plugins: [router] } })
  return { wrapper, router }
}

async function ask(wrapper, text = '宝玉和黛玉第一次见面是在第几回？') {
  await wrapper.find('textarea').setValue(text)
  await wrapper.find('[data-test="qa-submit"]').trigger('click')
  await flushPromises()
}

beforeEach(() => {
  askQuestion.mockReset()
})

describe('智能问答页', () => {
  it('提交问题后展示答案与可溯源证据', async () => {
    askQuestion.mockResolvedValue(QA_RESULT)
    const { wrapper } = await mountView()

    await ask(wrapper)

    expect(askQuestion).toHaveBeenCalledWith('1', '宝玉和黛玉第一次见面是在第几回？', { topK: 4 })
    expect(wrapper.find('[data-test="qa-answer"]').text()).toContain('第一次相见在第三回')
    expect(wrapper.find('[data-test="qa-evidence"]').text()).toContain('第三回')
    expect(wrapper.find('[data-test="qa-evidence"]').text()).toContain('已被答案引用 [E1]')
  })

  it('答案命中缓存时标注「缓存命中」，便于说明没有重复计费', async () => {
    askQuestion.mockResolvedValue({ ...QA_RESULT, cached: true })
    const { wrapper } = await mountView()

    await ask(wrapper)

    expect(wrapper.find('[data-test="qa-cached"]').exists()).toBe(true)
  })

  it('点击证据跳到对应章节正文', async () => {
    askQuestion.mockResolvedValue(QA_RESULT)
    const { wrapper, router } = await mountView()

    await ask(wrapper)
    await wrapper.find('.evidence-item').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/works/1/chapters/3')
  })

  it('问题为空时给出校验提示且不发起请求', async () => {
    const { wrapper } = await mountView()

    await wrapper.find('[data-test="qa-submit"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="qa-validation"]').text()).toContain('请输入问题')
    expect(askQuestion).not.toHaveBeenCalled()
  })

  it('原文中没有证据时明确答复未找到依据', async () => {
    askQuestion.mockResolvedValue({
      ...QA_RESULT,
      answer: '原文中未找到与问题相关的证据，无法给出有依据的答案。',
      found: false,
      citations: [],
      evidence: []
    })
    const { wrapper } = await mountView()

    await ask(wrapper, '量子纠缠与贝尔不等式')

    expect(wrapper.find('[data-test="qa-answer"]').text()).toContain('未找到')
    expect(wrapper.text()).toContain('没有检索到相关原文')
  })

  it('模型不可用时展示友好提示，不影响页面其它部分', async () => {
    const { ApiError } = await import('../../src/api/client')
    askQuestion.mockRejectedValue(
      new ApiError('大模型服务暂时不可用（已重试 3 次），请稍后再试；其余页面可正常使用。', {
        status: 503,
        code: 'LLM_UNAVAILABLE'
      })
    )
    const { wrapper } = await mountView()

    await ask(wrapper)

    expect(wrapper.find('[data-test="qa-error"]').text()).toContain('暂时不可用')
    expect(wrapper.find('textarea').exists()).toBe(true)
  })

  it('检索降级时展示降级提示', async () => {
    askQuestion.mockResolvedValue({ ...QA_RESULT, degraded: true })
    const { wrapper } = await mountView()

    await ask(wrapper)
    expect(wrapper.text()).toContain('检索服务已降级')
  })
})
