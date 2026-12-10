import { flushPromises, mount } from '@vue/test-utils'
import { describe, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../src/api', () => ({
  fetchGraph: vi.fn(),
  fetchWorks: vi.fn()
}))

vi.mock('../../src/components/GraphCanvas.vue', () => ({
  default: {
    name: 'GraphCanvas',
    props: ['nodes', 'edges', 'selectedId'],
    emits: ['select', 'rendered'],
    methods: {
      setMinWeight(value) {
        this.hiddenWeight = value
      }
    },
    template: '<div data-test="graph-stub"></div>'
  }
}))

const { fetchGraph } = await import('../../src/api')
const GraphView = (await import('../../src/views/GraphView.vue')).default

const GRAPH = {
  work_id: 1,
  truncated: false,
  nodes: [
    { id: 1, name: '贾宝玉', mention_count: 42, alias_list: ['宝玉'] },
    { id: 2, name: '林黛玉', mention_count: 38, alias_list: ['黛玉'] }
  ],
  edges: [
    { source: 1, target: 2, weight: 28, normalized_weight: 1 },
    { source: 1, target: 2, weight: 3, normalized_weight: 0.1 }
  ]
}

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/works/:workId/graph', component: GraphView },
      { path: '/works/:workId/characters/:characterId', component: { template: '<div />' } }
    ]
  })
  router.push('/works/1/graph')
  await router.isReady()
  const wrapper = mount(GraphView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  fetchGraph.mockReset()
})

describe('人物关系图谱页', () => {
  it('加载成功后渲染图谱并展示节点与关系统计', async () => {
    fetchGraph.mockResolvedValue(GRAPH)
    const { wrapper } = await mountView()

    expect(fetchGraph).toHaveBeenCalledTimes(1)
    expect(wrapper.find('[data-test="graph-stub"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('2 个节点 / 2 条关系')
  })

  it('点击节点后展示人物名称与总频次', async () => {
    fetchGraph.mockResolvedValue(GRAPH)
    const { wrapper } = await mountView()

    wrapper.findComponent({ name: 'GraphCanvas' }).vm.$emit('select', '1')
    await flushPromises()

    expect(wrapper.find('[data-test="node-name"]').text()).toBe('贾宝玉')
    expect(wrapper.find('[data-test="node-detail"]').text()).toContain('总频次 42')
  })

  it('拖动权重滑块只在本地过滤，不重新请求接口', async () => {
    fetchGraph.mockResolvedValue(GRAPH)
    const { wrapper } = await mountView()

    expect(wrapper.find('[data-test="edge-count"]').text()).toContain('显示 2 / 2 条')

    const slider = wrapper.findComponent({ name: 'ElSlider' })
    await slider.setValue(28)
    await flushPromises()

    expect(wrapper.find('[data-test="edge-count"]').text()).toContain('显示 1 / 2 条')
    expect(fetchGraph).toHaveBeenCalledTimes(1)
  })

  it('接口报错时展示错误提示并可重试', async () => {
    const { ApiError } = await import('../../src/api/client')
    fetchGraph.mockRejectedValueOnce(new ApiError('图谱接口不可用', { status: 500, code: 'X' }))
    const { wrapper } = await mountView()

    expect(wrapper.find('[data-test="state-panel"]').text()).toContain('加载失败')
    expect(wrapper.find('[data-test="state-panel"]').text()).toContain('图谱接口不可用')

    fetchGraph.mockResolvedValueOnce(GRAPH)
    await wrapper.find('[data-test="state-retry"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="graph-stub"]').exists()).toBe(true)
  })

  it('作品没有关系数据时展示空状态引导而非报错', async () => {
    fetchGraph.mockResolvedValue({ work_id: 2, nodes: [], edges: [], truncated: false })
    const { wrapper } = await mountView()

    expect(wrapper.text()).toContain('该作品还没有关系数据')
    expect(wrapper.find('[data-test="state-panel"]').classes()).toContain('state-empty')
  })
})
