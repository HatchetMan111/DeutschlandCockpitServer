async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      Accept: 'application/json',
      ...(options.headers || {}),
    },
  })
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
    request(`/api/refresh/${encodeURIComponent(sourceId)}`, { method: 'POST' }),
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
