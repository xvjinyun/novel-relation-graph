import { config } from '@vue/test-utils'
import ElementPlus from 'element-plus'

// 所有视图测试共享 Element Plus 组件（与 main.js 的全局注册保持一致）
config.global.plugins = [ElementPlus]

// jsdom 未实现下列浏览器 API，ECharts / Element Plus 挂载时会用到
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver = globalThis.ResizeObserver || ResizeObserverStub

if (!globalThis.matchMedia) {
  globalThis.matchMedia = () => ({
    matches: false,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() {
      return false
    }
  })
}

if (!globalThis.requestAnimationFrame) {
  globalThis.requestAnimationFrame = (callback) => setTimeout(() => callback(Date.now()), 0)
  globalThis.cancelAnimationFrame = (handle) => clearTimeout(handle)
}
