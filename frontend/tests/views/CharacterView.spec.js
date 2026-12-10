import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../src/api', () => ({
  fetchCharacter: vi.fn(),
  requestCharacterBio: vi.fn(),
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

const { fetchCharacter, requestCharacterBio } = await import('../../src/api')
const CharacterView = (await import('../../src/views/CharacterView.vue')).default

const CHARACTER = {
  id: 2,
  work_id: 1,
  name: '林黛玉',
  alias_list: ['黛玉', '林妹妹'],
  mention_count: 38,
  total_chapters: 6,
  relations: [
    { character_id: 1, name: '贾宝玉', weight: 28, normalized_weight: 1 },
    { character_id: 3, name: '薛宝钗', weight: 9, normalized_weight: 0.32 }
  ],
  appearance: [
    { chapter_no: 1, chapter_title: '第一回', count: 2 },
    { chapter_no: 3, chapter_title: '第三回', count: 4 }
  ]
}

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/works/:workId/graph', component: { template: '<div />' } },
      { path: '/works/:workId/characters/:characterId', component: CharacterView },
      { path: '/works/:workId/chapters/:chapterNo', component: { template: '<div />' } }
    ]
  })
  router.push('/works/1/characters/2')
  await router.isReady()
  const wrapper = mount(CharacterView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  fetchCharacter.mockReset()
  requestCharacterBio.mockReset()
})

describe('人物详情页', () => {
  it('展示名称、总频次与关系列表', async () => {
    fetchCharacter.mockResolvedValue(CHARACTER)
    const { wrapper } = await mountView()

    expect(wrapper.find('[data-test="character-name"]').text()).toBe('林黛玉')
    expect(wrapper.find('[data-test="character-count"]').text()).toContain('38')
    expect(wrapper.find('[data-test="relation-list"]').text()).toContain('贾宝玉')
    expect(wrapper.find('[data-test="relation-list"]').text()).toContain('共现 28 次')
  })

  it('关系列表保持后端返回的权重降序顺序', async () => {
    fetchCharacter.mockResolvedValue(CHARACTER)
    const { wrapper } = await mountView()

    const names = wrapper.findAll('.relation-name').map((item) => item.text())
    expect(names).toEqual(['贾宝玉', '薛宝钗'])
  })

  it('出场曲线横轴长度等于总章节数', async () => {
    fetchCharacter.mockResolvedValue(CHARACTER)
    const { wrapper } = await mountView()

    const chart = wrapper.findComponent({ name: 'BaseChart' })
    expect(chart.props('option').xAxis.data).toHaveLength(6)
  })

  it('点击曲线数据点跳转到对应章节', async () => {
    fetchCharacter.mockResolvedValue(CHARACTER)
    const { wrapper, router } = await mountView()

    wrapper.findComponent({ name: 'BaseChart' }).vm.$emit('point-click', 2)
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/works/1/chapters/3')
  })

  it('切换到另一人物时原地刷新为新人物的数据', async () => {
    fetchCharacter.mockImplementation((workId, characterId) =>
      Promise.resolve(
        characterId === '2'
          ? CHARACTER
          : { ...CHARACTER, id: 3, name: '薛宝钗', mention_count: 9, relations: [] }
      )
    )
    const { wrapper, router } = await mountView()
    expect(wrapper.find('[data-test="character-name"]').text()).toBe('林黛玉')

    router.push('/works/1/characters/3')
    await flushPromises()

    expect(fetchCharacter).toHaveBeenCalledTimes(2)
    expect(wrapper.find('[data-test="character-name"]').text()).toBe('薛宝钗')
  })

  it('人物无关系时展示空状态提示', async () => {
    fetchCharacter.mockResolvedValue({ ...CHARACTER, relations: [] })
    const { wrapper } = await mountView()

    expect(wrapper.text()).toContain('该人物暂无关系数据')
  })

  it('接口 404 时展示资源不存在而非白屏', async () => {
    const { ApiError } = await import('../../src/api/client')
    fetchCharacter.mockRejectedValue(new ApiError('人物不存在', { status: 404 }))
    const { wrapper } = await mountView()

    expect(wrapper.text()).toContain('资源不存在')
    expect(wrapper.find('[data-test="character-identity"]').exists()).toBe(false)
  })
})

describe('人物小传（AI）', () => {
  it('点击生成后展示小传并支持重新生成', async () => {
    fetchCharacter.mockResolvedValue(CHARACTER)
    requestCharacterBio.mockResolvedValue({
      work_id: 1,
      character_id: 2,
      name: '林黛玉',
      bio: '林黛玉出身书香门第，与贾宝玉情意相投。',
      cached: false,
      model: 'demo-model'
    })
    const { wrapper } = await mountView()

    await wrapper.find('[data-test="ai-generate"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="ai-text"]').text()).toContain('林黛玉出身书香门第')
    expect(requestCharacterBio).toHaveBeenCalledWith('1', '2', { refresh: false })

    await wrapper.find('[data-test="ai-refresh"]').trigger('click')
    await flushPromises()
    expect(requestCharacterBio).toHaveBeenLastCalledWith('1', '2', { refresh: true })
  })
})
