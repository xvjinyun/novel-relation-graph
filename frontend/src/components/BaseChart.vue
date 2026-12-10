<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  option: { type: Object, required: true },
  height: { type: Number, default: 300 }
})

const emit = defineEmits(['point-click'])

/** 判定「点中的数据点」的最大像素距离：手抖 1~2 px 也要算点中。 */
const POINT_HIT_RADIUS = 14

const container = ref(null)
let chart = null
let observer = null
let clickHandled = false

function render() {
  if (!chart) {
    return
  }
  chart.setOption(props.option, { notMerge: true })
}

function seriesData() {
  return props.option?.series?.[0]?.data ?? []
}

/**
 * 点中折线上的圆点时 ECharts 直接给 dataIndex；
 * 点中折线/面积（triggerLineEvent）时 dataIndex 为空，按像素反算最近的类目下标。
 */
function resolveDataIndex(params) {
  if (typeof params.dataIndex === 'number' && params.dataIndex >= 0) {
    return params.dataIndex
  }
  const total = seriesData().length
  if (!total || !params.event || props.option?.xAxis?.type !== 'category') {
    return null
  }
  const point = chart.convertFromPixel(
    { seriesIndex: params.seriesIndex ?? 0 },
    [params.event.offsetX, params.event.offsetY]
  )
  const value = Array.isArray(point) ? Number(point[0]) : Number.NaN
  if (!Number.isFinite(value)) {
    return null
  }
  const index = Math.round(value)
  return index >= 0 && index < total ? index : null
}

/**
 * 兜底：直接按像素找最近的数据点。
 * 折线图的数据点只有十来像素，ECharts 的命中判定对渲染细节很敏感，
 * 演示时容易出现「明明点在小圆点上却没反应」，这里用距离兜一层。
 */
function nearestIndexByPixel(x, y) {
  if (props.option?.xAxis?.type !== 'category') {
    return null
  }
  const data = seriesData()
  let best = null
  let bestDistance = Number.POSITIVE_INFINITY
  data.forEach((item, index) => {
    const raw = item && typeof item === 'object' ? item.value : item
    const pixel = chart.convertToPixel({ seriesIndex: 0 }, [index, raw])
    if (!Array.isArray(pixel)) {
      return
    }
    const distance = Math.hypot(pixel[0] - x, pixel[1] - y)
    if (distance < bestDistance) {
      bestDistance = distance
      best = index
    }
  })
  return best !== null && bestDistance <= POINT_HIT_RADIUS ? best : null
}

onMounted(() => {
  chart = echarts.init(container.value)
  // 每次按下都清空标记，避免上一次点击把兜底逻辑永久关掉
  chart.getZr().on('mousedown', () => {
    clickHandled = false
  })
  chart.on('click', (params) => {
    const index = resolveDataIndex(params)
    if (index !== null) {
      clickHandled = true
      emit('point-click', index)
    }
  })
  // 命中判定没给下标时（点在了圆点边缘或折线上），按屏幕距离补一刀
  chart.getZr().on('click', (event) => {
    if (clickHandled) {
      clickHandled = false
      return
    }
    const index = nearestIndexByPixel(event.offsetX, event.offsetY)
    if (index !== null) {
      emit('point-click', index)
    }
  })
  render()
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(container.value)
})

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})

watch(() => props.option, render, { deep: true })
</script>

<template>
  <div
    ref="container"
    class="base-chart"
    :style="{ height: `${height}px` }"
    data-test="base-chart"
  ></div>
</template>

<style scoped>
.base-chart {
  width: 100%;
}
</style>
