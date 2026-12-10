<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  option: { type: Object, required: true },
  height: { type: Number, default: 300 }
})

const emit = defineEmits(['point-click'])

const container = ref(null)
let chart = null
let observer = null

function render() {
  if (!chart) {
    return
  }
  chart.setOption(props.option, { notMerge: true })
}

onMounted(() => {
  chart = echarts.init(container.value)
  chart.on('click', (params) => {
    if (typeof params.dataIndex === 'number' && params.dataIndex >= 0) {
      emit('point-click', params.dataIndex)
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
