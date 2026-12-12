/**
 * ECharts 配置构建（纯函数，便于单测）。
 * 配色遵循中文习惯：正面情绪用红、负面情绪用绿。
 */

export const POSITIVE_COLOR = '#d64545'
export const NEGATIVE_COLOR = '#2f9e6b'
export const ZERO_COLOR = '#8a8a8a'

export function chapterLabel(chapterNo) {
  return `第 ${chapterNo} 章`
}

/** 出场频次折线：#17 人物详情页，横轴必须覆盖全书章节总数。 */
export function buildAppearanceOption(appearance = [], totalChapters = 0) {
  const counts = new Map(
    appearance.map((item) => [Number(item.chapter_no), Number(item.count) || 0])
  )
  const total = Math.max(Number(totalChapters) || 0, ...counts.keys(), 0)
  const chapterNos = Array.from({ length: total }, (_, index) => index + 1)

  return {
    grid: { left: 48, right: 24, top: 36, bottom: 40 },
    tooltip: {
      trigger: 'axis',
      formatter: (params) => {
        const point = params[0]
        return `${point.axisValue}<br/>出场 ${point.data} 次`
      }
    },
    xAxis: {
      type: 'category',
      name: '章节',
      boundaryGap: false,
      data: chapterNos.map(chapterLabel),
      axisLabel: { hideOverlap: true }
    },
    yAxis: {
      type: 'value',
      name: '出场次数',
      minInterval: 1,
      min: 0
    },
    series: [
      {
        name: '出场次数',
        type: 'line',
        smooth: false,
        // 数据点要大到能一眼看准并点中：演示时点击曲线要能跳到对应章节正文
        symbolSize: 10,
        // 折线本身也可点击，避免只有 10px 圆点才响应点击
        triggerLineEvent: true,
        emphasis: { scale: 1.4 },
        data: chapterNos.map((no) => counts.get(no) || 0),
        itemStyle: { color: '#33507a' },
        lineStyle: { width: 2 },
        areaStyle: { opacity: 0.12, color: '#7f9bc4' }
      }
    ]
  }
}

/** 情感曲线：#20，含零轴参考线与正负区间配色。 */
export function buildSentimentOption(points = []) {
  const labels = points.map((point) => chapterLabel(point.chapter_no))
  const scores = points.map((point) => Number(point.score) || 0)

  return {
    grid: { left: 52, right: 24, top: 36, bottom: 40 },
    tooltip: {
      trigger: 'axis',
      formatter: (params) => {
        const point = params[0]
        const item = points[point.dataIndex] || {}
        const value = Number(item.score) || 0
        const tone = value > 0 ? '偏正面' : value < 0 ? '偏负面' : '中性'
        return `${point.axisValue}　${value.toFixed(3)}（${tone}）`
      }
    },
    xAxis: {
      type: 'category',
      name: '章节',
      boundaryGap: false,
      data: labels,
      axisLabel: { hideOverlap: true }
    },
    yAxis: {
      type: 'value',
      name: '情感得分',
      min: -1,
      max: 1,
      splitLine: { lineStyle: { color: '#eef2f7' } }
    },
    visualMap: {
      show: false,
      dimension: 1,
      seriesIndex: 0,
      pieces: [
        { gt: 0, lte: 1, color: POSITIVE_COLOR },
        { gt: -1e-9, lte: 0, color: ZERO_COLOR },
        { gt: -1, lte: -1e-9, color: NEGATIVE_COLOR }
      ]
    },
    series: [
      {
        name: '情感得分',
        type: 'line',
        smooth: false,
        // 与出场曲线一致：点要够大、折线本身也能点，演示时点击才能跳到对应章节
        symbolSize: 10,
        triggerLineEvent: true,
        emphasis: { scale: 1.4 },
        data: scores,
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { type: 'dashed', color: ZERO_COLOR, width: 1 },
          label: { formatter: '零轴', position: 'insideEndTop', color: ZERO_COLOR },
          data: [{ yAxis: 0 }]
        },
        markArea: {
          silent: true,
          // 正负区间给对称底色：只给 0~1 上色会让负区间看起来「没有数据」，
          // 两块都淡色、颜色与折线正负一致，视觉上才平衡。
          data: [
            [
              { yAxis: 0, itemStyle: { color: 'rgba(214, 69, 69, 0.06)' } },
              { yAxis: 1 }
            ],
            [
              { yAxis: -1, itemStyle: { color: 'rgba(47, 158, 107, 0.06)' } },
              { yAxis: 0 }
            ]
          ]
        }
      }
    ]
  }
}
