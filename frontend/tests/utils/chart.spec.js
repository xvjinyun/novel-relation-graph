import { describe, expect, it } from 'vitest'
import {
  NEGATIVE_COLOR,
  POSITIVE_COLOR,
  buildAppearanceOption,
  buildSentimentOption
} from '../../src/utils/chart'

describe('情感曲线配置', () => {
  const points = [
    { chapter_no: 1, score: 0.18 },
    { chapter_no: 2, score: 0 },
    { chapter_no: 3, score: -0.26 },
    { chapter_no: 4, score: 0.44 }
  ]

  it('横轴覆盖全部章节且数据一一对应', () => {
    const option = buildSentimentOption(points)
    expect(option.xAxis.data).toEqual(['第 1 章', '第 2 章', '第 3 章', '第 4 章'])
    expect(option.series[0].data).toEqual([0.18, 0, -0.26, 0.44])
  })

  it('包含零轴参考线', () => {
    const option = buildSentimentOption(points)
    expect(option.series[0].markLine.data).toEqual([{ yAxis: 0 }])
    expect(option.yAxis.min).toBe(-1)
    expect(option.yAxis.max).toBe(1)
  })

  it('正负区间配色不同', () => {
    const option = buildSentimentOption(points)
    const colors = option.visualMap.pieces.map((piece) => piece.color)
    expect(colors).toContain(POSITIVE_COLOR)
    expect(colors).toContain(NEGATIVE_COLOR)
    expect(POSITIVE_COLOR).not.toBe(NEGATIVE_COLOR)
  })

  it('正负区间都有对称底色，负区间不是空白', () => {
    const option = buildSentimentOption(points)
    const areas = option.series[0].markArea.data
    expect(areas).toHaveLength(2)

    const [positiveArea, negativeArea] = areas
    expect(positiveArea[0].yAxis).toBe(0)
    expect(positiveArea[1].yAxis).toBe(1)
    expect(negativeArea[0].yAxis).toBe(-1)
    expect(negativeArea[1].yAxis).toBe(0)
    expect(negativeArea[0].itemStyle.color).not.toBe(positiveArea[0].itemStyle.color)
  })

  it('空数据也能生成合法配置，不抛异常', () => {
    const option = buildSentimentOption([])
    expect(option.xAxis.data).toEqual([])
    expect(option.series[0].data).toEqual([])
  })
})

describe('出场曲线配置', () => {
  it('横轴长度等于作品总章节数，缺失章节补 0', () => {
    const appearance = [
      { chapter_no: 2, count: 5 },
      { chapter_no: 4, count: 3 }
    ]
    const option = buildAppearanceOption(appearance, 5)
    expect(option.xAxis.data).toHaveLength(5)
    expect(option.series[0].data).toEqual([0, 5, 0, 3, 0])
  })

  it('总章节数缺失时按最大章节号补齐', () => {
    const option = buildAppearanceOption([{ chapter_no: 3, count: 1 }], 0)
    expect(option.xAxis.data).toHaveLength(3)
  })
})
