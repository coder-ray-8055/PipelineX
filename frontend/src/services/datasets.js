const base = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

export const datasetUrl = path => base + '/api/datasets' + path

export async function datasetRequest(path = '', options) {
  let response
  try {
    response = await fetch(datasetUrl(path), options)
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('The workspace could not be reached. Check that the local server is running and try again.')
  }
  if (!response.ok) {
    const result = await response.json().catch(() => null)
    const error = new Error(typeof result?.detail === 'string' ? result.detail : 'This request could not be completed. Check your choices and try again.')
    error.status = response.status
    throw error
  }
  return response.status === 204 ? undefined : response.json()
}



