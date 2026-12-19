import { apiRequest, apiUrl } from './api'
export const datasetUrl = path => apiUrl('/api/datasets' + path)
export const datasetRequest = (path = '', options) => apiRequest('/api/datasets' + path, options)
