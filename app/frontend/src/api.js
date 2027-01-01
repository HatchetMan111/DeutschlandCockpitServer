const DEFAULT_TIMEOUT_MS = 20000

function notify(channel) {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(channel))
  }
}

async function request(path, options = {}) {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, ...fetchOptions } = options
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)
  let response
  try {
    response = await fetch(path, {
      ...fetchOptions,
      signal: controller.signal,
      cache: 'no-store',
      headers: {
        Accept: 'application/json',
        ...(fetchOptions.headers || {}),
      },
    })
  } catch (cause) {
    window.clearTimeout(timer)
    notify('dc:api-unreachable')
    const timedOut = cause?.name === 'AbortError'
    const error = new Error(
      timedOut
        ? 'Zeitüberschreitung – der Server antwortet nicht. Bitte erneut versuchen.'
        : 'Keine Verbindung zum Server. Prüfe die Netzwerkverbindung und ob der Dienst läuft.',
    )
    error.network = true
    error.timedOut = timedOut
    throw error
  }
  window.clearTimeout(timer)
  notify('dc:api-reachable')
  let body = null
  try {
    body = await response.json()
  } catch {
    body = null
  }
  if (!response.ok) {
    const detail = body?.detail
    let message = `HTTP ${response.status}`
    if (typeof detail === 'string') message = detail
    else if (detail && typeof detail === 'object') message = detail.message || JSON.stringify(detail)
    else if (response.status >= 500) message = `Serverfehler (HTTP ${response.status}). Bitte erneut versuchen.`
    const error = new Error(message)
    error.status = response.status
    error.retryAfter = response.headers.get('Retry-After')
    throw error
  }
  return body
}

function withQuery(path, params = {}) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '') continue
    search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `${path}?${query}` : path
}

export const api = {
  health: () => request('/health'),
  overview: () => request('/api/overview'),
  catalog: () => request('/api/catalog'),
  source: (sourceId) => request(`/api/sources/${encodeURIComponent(sourceId)}`),
  items: (params) => request(withQuery('/api/items', params)),
  item: (itemId) => request(`/api/items/${encodeURIComponent(itemId)}`),
  map: (params) => request(withQuery('/api/map', params)),
  refresh: (sourceId) =>
    request(`/api/refresh/${encodeURIComponent(sourceId)}`, { method: 'POST', timeoutMs: 90000 }),
  keys: () => request('/api/keys'),
  setKey: (sourceId, value) =>
    request(`/api/keys/${encodeURIComponent(sourceId)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ value }),
    }),
  deleteKey: (sourceId) =>
    request(`/api/keys/${encodeURIComponent(sourceId)}`, { method: 'DELETE' }),
}
