import { formatDecimal, formatMw } from '../format.js'

export function MixBar({ mix, compact = false }) {
  const entries = (mix || []).filter((entry) => Number(entry.mw) > 0)
  const total = entries.reduce((sum, entry) => sum + Number(entry.mw || 0), 0)
  if (!entries.length || total <= 0) {
    return <div className="muted small">Keine Erzeugungsdaten verfügbar.</div>
  }
  return (
    <div className="mix-bar-wrap">
      <div className="mix-bar" role="img" aria-label="Erzeugungsmix nach Energieträgern">
        {entries.map((entry) => (
          <span
            key={entry.key || entry.label}
            className="mix-segment"
            style={{
              width: `${Math.max(1, (Number(entry.mw) / total) * 100)}%`,
              background: entry.color || '#64748b',
            }}
            title={`${entry.label}: ${formatMw(entry.mw)}`}
          />
        ))}
      </div>
      {!compact && (
        <div className="mix-legend">
          {entries.map((entry) => (
            <span className="mix-legend-item" key={entry.key || entry.label}>
              <span className="legend-swatch" style={{ background: entry.color || '#64748b' }} />
              <span>{entry.label}</span>
              <strong>{formatMw(entry.mw)}</strong>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export function SparkChart({ series, height = 168 }) {
  const points = (series || []).filter((entry) => entry && entry.load_mw !== null && entry.load_mw !== undefined)
  if (points.length < 2) {
    return <div className="muted small">Noch keine Zeitreihe verfügbar.</div>
  }
  const width = 560
  const padTop = 12
  const padBottom = 22
  const chartHeight = height - padTop - padBottom
  const values = []
  for (const point of points) {
    values.push(Number(point.load_mw || 0))
    if (point.renewable_mw !== null && point.renewable_mw !== undefined) values.push(Number(point.renewable_mw))
  }
  const max = Math.max(...values, 1)
  const stepX = width / (points.length - 1)
  const y = (value) => padTop + chartHeight - (Number(value || 0) / max) * chartHeight
  const buildPoints = (key) =>
    points
      .map((point, index) => `${(index * stepX).toFixed(1)},${y(point[key]).toFixed(1)}`)
      .join(' ')
  const loadPoints = buildPoints('load_mw')
  const renewablePoints = buildPoints('renewable_mw')
  const labels = points.map((point) => point.timestamp || '')
  const startLabel = labels[0] ? new Date(labels[0]).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' }) : ''
  const endLabel = labels[labels.length - 1]
    ? new Date(labels[labels.length - 1]).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
    : ''

  return (
    <div className="spark-chart">
      <div className="chart-legend">
        <span><i className="legend-line line-load" /> Netzlast</span>
        <span><i className="legend-line line-renewable" /> Erneuerbare</span>
        <span className="chart-max">Max. {formatMw(max)}</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Verlauf von Netzlast und erneuerbarer Erzeugung">
        <line x1="0" y1={padTop} x2={width} y2={padTop} className="chart-grid" />
        <line x1="0" y1={padTop + chartHeight / 2} x2={width} y2={padTop + chartHeight / 2} className="chart-grid" />
        <line x1="0" y1={padTop + chartHeight} x2={width} y2={padTop + chartHeight} className="chart-grid" />
        <polyline points={renewablePoints} className="chart-line line-renewable" fill="none" vectorEffect="non-scaling-stroke" />
        <polyline points={loadPoints} className="chart-line line-load" fill="none" vectorEffect="non-scaling-stroke" />
        <text x="0" y={height - 4} className="chart-axis">{startLabel}</text>
        <text x={width} y={height - 4} textAnchor="end" className="chart-axis">{endLabel}</text>
      </svg>
      <div className="chart-foot">
        <span>Netzlast zuletzt: <strong>{formatMw(points[points.length - 1].load_mw)}</strong></span>
        <span>Erneuerbare zuletzt: <strong>{formatMw(points[points.length - 1].renewable_mw)}</strong></span>
      </div>
    </div>
  )
}

export function HistogramBars({ histogram }) {
  const entries = histogram || []
  const max = Math.max(...entries.map((entry) => Number(entry.count || 0)), 1)
  if (!entries.length) return null
  return (
    <div className="histogram" role="img" aria-label="Verteilung der Messwerte">
      {entries.map((entry) => (
        <div className="histogram-col" key={entry.label}>
          <div className="histogram-bar-track">
            <div
              className="histogram-bar"
              style={{ height: `${Math.max(3, (Number(entry.count || 0) / max) * 100)}%` }}
              title={`${entry.label} µSv/h: ${entry.count} Messstellen`}
            />
          </div>
          <span className="histogram-count">{entry.count}</span>
          <span className="histogram-label">{entry.label}</span>
        </div>
      ))}
    </div>
  )
}

export function StatBlock({ label, value, hint }) {
  return (
    <div className="stat-block">
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value}</strong>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  )
}

export function MiniBars({ values, color = '#1d5f8a' }) {
  const max = Math.max(...values, 1)
  return (
    <div className="mini-bars" aria-hidden="true">
      {values.map((value, index) => (
        <span
          key={index}
          style={{ height: `${Math.max(8, (value / max) * 100)}%`, background: color }}
        />
      ))}
    </div>
  )
}

export function formatMixShare(mix) {
  const total = (mix || []).reduce((sum, entry) => sum + Number(entry.mw || 0), 0)
  if (!total) return '–'
  return `${formatDecimal((Number(mix?.[0]?.mw || 0) / total) * 100, 0)} %`
}
