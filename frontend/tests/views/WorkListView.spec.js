import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../src/api', () => ({
  fetchWorks: vi.fn(),
  fetchGraph: vi.fn()
}))

const { fetchWorks } = await import('../../src/api')
const WorkListView = (await import('../../src/views/WorkListView.vue')).default

const WORKS = [
  {
    id: 1,
    title: '红楼梦（演示节选）',
    author: '曹雪芹',
    chapter_count: 6,
    character_count: 8,
    relation_count: 11,
    sentiment_ready: true
  }
]

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: WorkListView },
      { path: '/works/:workId/graph', component: { template: '<div />' } },
      { path: '/works/:workId/sentiment', component: { template: '<div />' } },
      { path: '/works/:workId/qa', component: { template: '<div />' } }
    ]
  })
  router.push('/')
  await router.isReady()
  const wrapper = mount(WorkListView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  fetchWorks.mockReset()
})

describe('作品库页面', () => {
  it('展示作品与统计信息', async () => {
    fetchWorks.mockResolvedValue(WORKS)
    const { wrapper } = await mountView()

    expect(wrapper.find('[data-test="work-list"]').text()).toContain('红楼梦（演示节选）')
    expect(wrapper.text()).toContain('章节 6')
    expect(wrapper.text()).toContain('人物 8')
    expect(wrapper.text()).toContain('关系 11')
    expect(wrapper.text()).toContain('情感数据就绪')
  })

  it('作品库为空时展示空状态', async () => {
    fetchWorks.mockResolvedValue([])
    const { wrapper } = await mountView()
    expect(wrapper.find('[data-test="state-panel"]').classes()).toContain('state-empty')
  })

  it('接口失败时展示错误与重试按钮', async () => {
    fetchWorks.mockRejectedValueOnce(new Error('接口超时'))
    const { wrapper } = await mountView()

    const panel = wrapper.find('[data-test="state-panel"]')
    expect(panel.text()).toContain('加载失败')
    expect(wrapper.find('[data-test="state-retry"]').exists()).toBe(true)
  })
})
