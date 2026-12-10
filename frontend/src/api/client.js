import axios from 'axios'

/**
 * 统一的接口错误。
 * FastAPI 的错误体有两种形状：`detail` 为字符串，或为 { code, message } 对象，
 * 这里统一归一化，前端只需读 message / status / code。
 */
export class ApiError extends Error {
  constructor(message, { status = 0, code = '' } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }

  get isNotFound() {
    return this.status === 404
  }

  get isUnavailable() {
    return this.status === 503 || this.status === 502
  }
}

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: Number(import.meta.env.VITE_API_TIMEOUT || 15000)
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status ?? 0
    const detail = error.response?.data?.detail
    const code = typeof detail === 'object' && detail !== null ? detail.code || '' : ''
    let message = ''
    if (typeof detail === 'string') {
      message = detail
    } else if (detail && typeof detail.message === 'string') {
      message = detail.message
    } else if (error.code === 'ECONNABORTED') {
      message = '请求超时，请稍后重试'
    } else if (status === 0) {
      message = '无法连接服务，请确认后端是否已启动'
    } else {
      message = `请求失败（HTTP ${status}）`
    }
    return Promise.reject(new ApiError(message, { status, code }))
  }
)

export async function request(config) {
  const { data } = await http.request(config)
  return data
}

export default http
