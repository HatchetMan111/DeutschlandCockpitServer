export const SEVERITIES = ['info', 'low', 'moderate', 'severe', 'extreme']

export const SEVERITY_LABELS = {
  info: 'Info',
  low: 'Gering',
  moderate: 'Erhöht',
  severe: 'Schwer',
  extreme: 'Extrem',
}

export const CATEGORY_LABELS = {
  warnungen: 'Warnungen',
  wetter: 'Wetter',
  verkehr: 'Verkehr',
  energie: 'Energie',
  wasser: 'Wasser',
  gesundheit: 'Gesundheit',
  umwelt: 'Umwelt',
  reisen: 'Reisen',
  nachrichten: 'Nachrichten',
  kalender: 'Kalender',
  gesellschaft: 'Gesellschaft',
  wirtschaft: 'Wirtschaft',
  verwaltung: 'Verwaltung',
  bildung: 'Bildung',
  geo: 'Geografie',
}

export const CATEGORY_ORDER = [
  'warnungen',
  'wetter',
  'verkehr',
  'energie',
  'wasser',
  'gesundheit',
  'umwelt',
  'reisen',
  'nachrichten',
  'kalender',
  'gesellschaft',
  'wirtschaft',
  'verwaltung',
  'bildung',
  'geo',
]

export const KIND_LABELS = {
  live: 'Live',
  lookup: 'Nachschlagewerk',
  dataset: 'Datensatz',
  key_required: 'API-Key nötig',
  unavailable: 'Nicht verfügbar',
}

export const AUTH_LABELS = {
  none: 'Ohne Key',
  api_key: 'API-Key',
  registration: 'Registrierung',
  unknown: 'Unklar',
  n_a: '–',
  'n/a': '–',
}

export const STATUS_LABELS = {
  ok: 'Aktuell',
  stale: 'Veraltet',
  failing: 'Fehler',
  pending: 'Wartet',
  catalog_only: 'Katalog',
}

export const STATE_NAMES = [
  'Baden-Württemberg',
  'Bayern',
  'Berlin',
  'Brandenburg',
  'Bremen',
  'Hamburg',
  'Hessen',
  'Mecklenburg-Vorpommern',
  'Niedersachsen',
  'Nordrhein-Westfalen',
  'Rheinland-Pfalz',
  'Saarland',
  'Sachsen',
  'Sachsen-Anhalt',
  'Schleswig-Holstein',
  'Thüringen',
]

export function severityLabel(value) {
  return SEVERITY_LABELS[value] || value || 'Info'
}

export function categoryLabel(value) {
  return CATEGORY_LABELS[value] || value || 'Sonstiges'
}

export function kindLabel(value) {
  return KIND_LABELS[value] || value || 'Quelle'
}

export function authLabel(value) {
  return AUTH_LABELS[value] || value || 'Unklar'
}

export function statusLabel(value) {
  return STATUS_LABELS[value] || value || 'Unbekannt'
}

export function formatNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '–'
  return new Intl.NumberFormat('de-DE', {
    maximumFractionDigits: digits,
    minimumFractionDigits: 0,
  }).format(Number(value))
}

export function formatDecimal(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '–'
  return new Intl.NumberFormat('de-DE', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(Number(value))
}

export function formatMw(mw) {
  if (mw === null || mw === undefined || Number.isNaN(Number(mw))) return '–'
  const value = Number(mw)
  if (Math.abs(value) >= 1000) return `${formatDecimal(value / 1000, 1)} GW`
  return `${formatNumber(value, 0)} MW`
}

export function formatPercent(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '–'
  return `${formatDecimal(value, 1)} %`
}

export function formatDuration(ms) {
  if (ms === null || ms === undefined) return '–'
  if (ms < 1000) return `${formatNumber(ms, 0)} ms`
  return `${formatDecimal(ms / 1000, 1)} s`
}

export function formatPoll(seconds) {
  const value = Number(seconds || 0)
  if (!value) return '–'
  if (value < 60) return `${value} s`
  if (value < 3600) return `${Math.round(value / 60)} Min.`
  if (value < 86400) return `${formatDecimal(value / 3600, value % 3600 === 0 ? 0 : 1)} Std.`
  return `${formatDecimal(value / 86400, 1)} Tage`
}

export function parseDate(value) {
  if (!value) return null
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return new Date(`${value}T12:00:00`)
  }
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatDate(value, options = {}) {
  const date = parseDate(value)
  if (!date) return '–'
  return date.toLocaleDateString('de-DE', {
    day: '2-digit',
    month: 'short',
    year: options.year === false ? undefined : 'numeric',
  })
}

export function formatDateTime(value) {
  const date = parseDate(value)
  if (!date) return '–'
  return date.toLocaleString('de-DE', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatTime(value) {
  const date = parseDate(value)
  if (!date) return '–'
  return date.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
}

export function timeAgo(value, now = new Date()) {
  const date = parseDate(value)
  if (!date) return '–'
  const diffSeconds = Math.round((now.getTime() - date.getTime()) / 1000)
  if (diffSeconds < 45) return 'gerade eben'
  if (diffSeconds < 3600) return `vor ${Math.max(1, Math.round(diffSeconds / 60))} Min.`
  if (diffSeconds < 86400) return `vor ${Math.round(diffSeconds / 3600)} Std.`
  if (diffSeconds < 7 * 86400) return `vor ${Math.round(diffSeconds / 86400)} Tg.`
  return formatDate(date)
}

export function daysUntil(value, now = new Date()) {
  const date = parseDate(value)
  if (!date) return null
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const target = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  return Math.round((target.getTime() - today.getTime()) / 86400000)
}

export function relativeDay(value) {
  const days = daysUntil(value)
  if (days === null) return '–'
  if (days === 0) return 'heute'
  if (days === 1) return 'morgen'
  if (days > 1) return `in ${days} Tagen`
  if (days === -1) return 'gestern'
  return `vor ${Math.abs(days)} Tagen`
}

export function shortText(value, max = 160) {
  const text = String(value || '').replace(/\s+/g, ' ').trim()
  if (text.length <= max) return text
  return `${text.slice(0, max - 1).trim()}…`
}

export function countBy(items, key) {
  const result = {}
  for (const item of items || []) {
    const value = item[key] || 'unbekannt'
    result[value] = (result[value] || 0) + 1
  }
  return result
}
