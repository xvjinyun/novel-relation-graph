import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../src/api', () => ({
  fetchSentiment: vi.fn(),
  fetchCharacter: vi.fn(),
  fetchChapter: vi.fn(),
  fetchGraph: vi.fn(),
  fetchWorks: vi.fn()
}))

vi.mock('../../src/components/BaseChart.vue', () => ({
  default: {
    name: 'BaseChart',
    props: ['option', 'height'],
    emits: ['point-click'],
    template: '<div data-test="chart-stub"></div>'
  }
}))

const { fetchSentiment } = await import('../../src/api')
const SentimentView = (await import('../../src/views/SentimentView.vue')).default

const SENTIMENT = {
  work_id: 1,
  total_chapters: 4,
  pending: false,
  points: [
    { chapter_no: 1, title: '第一回', score: 0.18, status: 'ok' },
    { chapter_no: 2, title: '第二回', score: 0.05, status: 'ok' },
    { chapter_no: 3, title: '第三回', score: -0.26, status: 'ok' },
    { chapter_no: 4, title: '第四回', score: 0.44, status: 'ok' }
  ]
}

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/works/:workId/graph', component: { template: '<div />' } },
      { path: '/works/:workId/sentiment', component: SentimentView },
      { path: '/works/:workId/chapters/:chapterNo', component: { template: '<div />' } }
    ]
  })
  router.push('/works/1/sentiment')
  await router.isReady()
  const wrapper = mount(SentimentView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  fetchSentiment.mockReset()
})

describe('情感曲线页', () => {
  it('渲染全部章节的情感得分折线', async () => {
    fetchSentiment.mockResolvedValue(SENTIMENT)
    const { wrapper } = await mountView()

    const option = wrapper.findComponent({ name: 'BaseChart' }).props('option')
    expect(option.xAxis.data).toHaveLength(4)
    expect(option.series[0].data).toEqual([0.18, 0.05, -0.26, 0.44])
  })

  it('零轴参考线正确显示', async () => {
    fetchSentiment.mockResolvedValue(SENTIMENT)
    const { wrapper } = await mountView()

    const option = wrapper.findComponent({ name: 'BaseChart' }).props('option')
    expect(option.series[0].markLine.data).toEqual([{ yAxis: 0 }])
  })

  it('点击数据点跳转到对应章节正文', async () => {
    fetchSentiment.mockResolvedValue(SENTIMENT)
    const { wrapper, router } = await mountView()

    wrapper.findComponent({ name: 'BaseChart' }).vm.$emit('point-click', 2)
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/works/1/chapters/3')
  })

  it('情感计算未完成时展示处理中状态而非报错', async () => {
    fetchSentiment.mockResolvedValue({
      work_id: 1,
      total_chapters: 4,
      pending: true,
      points: [
        { chapter_no: 1, title: '第一回', score: 0, status: 'pending' },
        { chapter_no: 2, title: '第二回', score: 0, status: 'pending' }
      ]
    })
    const { wrapper } = await mountView()

    expect(wrapper.text()).toContain('情感计算进行中')
    expect(wrapper.find('[data-test="state-panel"]').classes()).toContain('state-pending')
  })

  it('部分章节完成时展示进度提示并仍渲染曲线', async () => {
    fetchSentiment.mockResolvedValue({
      ...SENTIMENT,
      pending: true,
      points: [
        { chapter_no: 1, title: '第一回', score: 0.2, status: 'ok' },
        { chapter_no: 2, title: '第二回', score: 0, status: 'pending' }
      ]
    })
    const { wrapper } = await mountView()

    expect(wrapper.text()).toContain('已完成 1 / 4 章')
    expect(wrapper.findComponent({ name: 'BaseChart' }).exists()).toBe(true)
  })

  it('作品没有章节时给出空状态，而不是一直「计算中」', async () => {
    fetchSentiment.mockResolvedValue({
      work_id: 1,
      total_chapters: 0,
      pending: true,
      points: []
    })
    const { wrapper } = await mountView()

    expect(wrapper.find('[data-test="state-panel"]').classes()).toContain('state-empty')
    expect(wrapper.text()).toContain('该作品还没有章节')
    expect(wrapper.text()).not.toContain('情感计算进行中')
  })

  it('接口报错时展示错误提示且不白屏', async () => {
    fetchSentiment.mockRejectedValue(new Error('情感接口不可用'))
    const { wrapper } = await mountView()

    expect(wrapper.find('[data-test="state-panel"]').text()).toContain('加载失败')
    expect(wrapper.find('[data-test="state-retry"]').exists()).toBe(true)
  })
})
