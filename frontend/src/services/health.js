export async function checkHealth(signal) {
  const base = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')
  const response = await fetch(base + '/api/health', { signal })
  if (!response.ok) throw new Error('Health request failed')
  const data = await response.json()
  if (data.status !== 'ok' || typeof data.service !== 'string') throw new Error('Unexpected health response')
  return data
}

