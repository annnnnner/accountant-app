import { API_BASE_URL } from '@/config'

export function getApiBase() {
  const manualBase = uni.getStorageSync('API_BASE')
  if (manualBase) return manualBase
  return API_BASE_URL
}

export function buildApiUrl(path) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${getApiBase()}${normalizedPath}`
}

export function setApiBaseForCurrentDevice(baseUrl) {
  uni.setStorageSync('API_BASE', String(baseUrl || '').trim())
}
