const base = (import.meta.env?.VITE_API_BASE_URL ?? (import.meta.env?.PROD ? '' : 'http://127.0.0.1:8000')).replace(/\/+$/, '')
let csrf = ''
let sessionRevision = 0
export const apiUrl = path => base + path
export const setCsrf = value => {
  if(csrf !== (value || ''))sessionRevision++
  csrf = value || ''
}

export async function apiRequest(path, options = {}) {
  const revision=sessionRevision
  const checkCurrent=()=>{
    if(options.signal?.aborted || revision!==sessionRevision)throw new DOMException('Request is no longer current','AbortError')
  }
  checkCurrent()
  const headers = new Headers(options.headers)
  if (options.method && options.method !== 'GET') {
    if (csrf) headers.set('X-CSRF-Token', csrf)
    if (path.startsWith('/api/datasets/')) headers.set('X-Operation-ID', crypto.randomUUID().replaceAll('-', ''))
  }
  let response
  try { response = await fetch(apiUrl(path), { ...options, headers, credentials: 'include' }) }
  catch (error) {
    checkCurrent()
    if (error.name === 'AbortError') throw error
    throw new Error('The workspace could not be reached. Check that the local server is running and try again.')
  }
  checkCurrent()
  if (!response.ok) {
    const result = await response.json().catch(() => null)
    checkCurrent()
    const error = new Error(typeof result?.detail === 'string' ? result.detail : 'This request could not be completed. Check your choices and try again.')
    error.status = response.status
    if (response.status === 401 && !path.startsWith('/api/auth/')) window.dispatchEvent(new Event('pipelinex:expired'))
    throw error
  }
  const result=response.status===204?undefined:await response.json()
  checkCurrent()
  return result
}
export const jsonRequest = (path, method, body) => apiRequest(path, { method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body) })
