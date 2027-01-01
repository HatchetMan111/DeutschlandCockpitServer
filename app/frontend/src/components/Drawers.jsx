import { useEffect, useId, useRef, useState } from 'react'
import {
  ArrowUpRight,
  CalendarDays,
  Clock,
  ExternalLink,
  KeyRound,
  MapPin,
  RefreshCw,
  X,
} from 'lucide-react'
import { api } from '../api.js'
import {
  authLabel,
  categoryLabel,
  formatDate,
  formatDateTime,
  formatDecimal,
  formatDuration,
  formatMw,
  formatNumber,
  formatPercent,
  formatPoll,
  kindLabel,
  relativeDay,
  severityLabel,
  shortText,
  timeAgo,
} from '../format.js'
import { sourceMeta } from '../sourceMeta.js'
import { SeverityBadge, StatusBadge } from './Badges.jsx'
import { HistogramBars, MixBar, SparkChart } from './Charts.jsx'

function DrawerShell({ open, onClose, title, kicker, children, footer }) {
  const titleId = useId()
  const dialogRef = useRef(null)
  const closeRef = useRef(null)
  const previousFocus = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    previousFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const focusTimer = window.setTimeout(() => closeRef.current?.focus(), 0)
    const onKey = (event) => {
      if (event.key === 'Escape') {
        onClose()
        return
      }
      if (event.key !== 'Tab') return
      const root = dialogRef.current
      if (!root) return
      const focusable = Array.from(
        root.querySelectorAll(
          'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])',
        ),
      ).filter((element) => element.offsetParent !== null || element === document.activeElement)
      if (!focusable.length) {
        event.preventDefault()
        return
      }
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      window.clearTimeout(focusTimer)
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = previousOverflow
      previousFocus.current?.focus?.()
    }
  }, [open, onClose])

  if (!open) return null
  return (
    <div className="drawer-overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <aside
        ref={dialogRef}
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <header className="drawer-head">
          <div>
            {kicker && <span className="drawer-kicker">{kicker}</span>}
            <h2 id={titleId}>{title}</h2>
          </div>
          <button ref={closeRef} type="button" className="icon-button" onClick={onClose} aria-label="Schließen">
            <X size={20} aria-hidden="true" />
          </button>
        </header>
        <div className="drawer-body">{children}</div>
        {footer && <footer className="drawer-foot">{footer}</footer>}
      </aside>
    </div>
  )
}

function ScalarSummary({ summary }) {
  const scalars = Object.entries(summary || {}).filter(
    ([, value]) => value === null || ['string', 'number', 'boolean'].includes(typeof value),
  )
  const complex = Object.entries(summary || {}).filter(
    ([, value]) => value !== null && typeof value === 'object',
  )
  return (
    <>
      {scalars.length > 0 && (
        <dl className="kv-grid">
          {scalars.map(([key, value]) => (
            <div key={key}>
              <dt>{key.replaceAll('_', ' ')}</dt>
              <dd>
                {value === null || value === undefined
                  ? '–'
                  : typeof value === 'number'
                    ? formatNumber(value, 2)
                    : String(value)}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {complex.length > 0 && (
        <details className="json-details">
          <summary>Weitere Kennzahlen ({complex.length})</summary>
          <pre>{JSON.stringify(Object.fromEntries(complex), null, 2)}</pre>
        </details>
      )}
    </>
  )
}

function FeiertageList({ entries }) {
  if (!entries?.length) return null
  return (
    <ul className="holiday-list">
      {entries.map((entry) => (
        <li key={`${entry.date}-${entry.name}`}>
          <span className="holiday-date">
            <CalendarDays size={14} />
            {formatDate(entry.date)} · {relativeDay(entry.date)}
          </span>
          <strong>{entry.name}</strong>
          <span className="muted small">{entry.states?.join(', ')}</span>
        </li>
      ))}
    </ul>
  )
}

function SourceSummary({ sourceId, summary, data }) {
  if (!summary || Object.keys(summary).length === 0) {
    return <p className="muted">Für diese Quelle liegen noch keine Kennzahlen vor.</p>
  }
  if (sourceId === 'smard') {
    return (
      <div className="detail-chart">
        <div className="kpi-inline">
          <span>Netzlast <strong>{formatMw(summary.load_mw)}</strong></span>
          <span>Erneuerbare <strong>{formatMw(summary.renewable_mw)}</strong></span>
          <span>Anteil an Last <strong>{formatPercent(summary.renewable_share_pct)}</strong></span>
        </div>
        <SparkChart series={data?.series || []} />
        <MixBar mix={data?.mix || summary.mix || []} />
      </div>
    )
  }
  if (sourceId === 'feiertage') {
    return <FeiertageList entries={summary.next || []} />
  }
  if (sourceId === 'strahlenschutz' && data?.histogram) {
    return (
      <>
        <ScalarSummary summary={summary} />
        <h3 className="detail-subtitle">Verteilung der Ortsdosisleistung (µSv/h)</h3>
        <HistogramBars histogram={data.histogram} />
      </>
    )
  }
  return <ScalarSummary summary={summary} />
}

export function SourceDrawer({ sourceId, onClose, onOpenFeed }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    if (!sourceId) return undefined
    let cancelled = false
    setLoading(true)
    setError('')
    setData(null)
    api
      .source(sourceId)
      .then((payload) => {
        if (!cancelled) setData(payload)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Quelle konnte nicht geladen werden.')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [sourceId, reloadToken])

  const source = data?.source
  const status = data?.status
  const meta = sourceMeta(sourceId)
  const Icon = meta.Icon
  const isLive = source?.kind === 'live'

  return (
    <DrawerShell
      open={Boolean(sourceId)}
      onClose={onClose}
      kicker={source ? `${categoryLabel(source.category)} · ${kindLabel(source.kind)}` : 'Quelle'}
      title={source?.name || 'Quelle wird geladen'}
      footer={
        source && (
          <div className="drawer-actions">
            {isLive && onOpenFeed && (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  onOpenFeed(source.id)
                  onClose()
                }}
              >
                Meldungen dieser Quelle
              </button>
            )}
            {source.upstream_url && (
              <a className="btn btn-ghost" href={source.upstream_url} target="_blank" rel="noreferrer">
                Quelle öffnen <ExternalLink size={15} />
              </a>
            )}
          </div>
        )
      }
    >
      {loading && <div className="loading-block">Quelle wird geladen …</div>}
      {error && (
        <div className="error-box" role="alert">
          {error}{' '}
          <button type="button" className="text-button" onClick={() => setReloadToken((value) => value + 1)}>
            Erneut versuchen
          </button>
        </div>
      )}
      {data && source && (
        <>
          <div className="drawer-source-head">
            <span className={`icon-tile tone-${meta.tone}`}>
              <Icon size={22} />
            </span>
            <div>
              <p className="muted">{source.publisher || 'Herausgeber unbekannt'}</p>
              {isLive && status ? <StatusBadge status={status.status} /> : <span className="badge kind-badge">{kindLabel(source.kind)}</span>}
            </div>
          </div>
          <p className="drawer-description">{source.description}</p>

          {data.key && (
            <div className={`key-drawer-box ${data.key.configured ? 'configured' : 'missing'}`}>
              <div>
                <span className="key-drawer-label">API-Key</span>
                <strong>
                  {data.key.configured
                    ? `Hinterlegt (${data.key.masked})`
                    : 'Nicht hinterlegt'}
                </strong>
                {data.key.updated_at && (
                  <small>gespeichert {formatDateTime(data.key.updated_at)}</small>
                )}
              </div>
              <a className="text-button" href="#/keys" onClick={onClose}>
                <KeyRound size={14} /> {data.key.configured ? 'Verwalten' : 'Key setzen'}
              </a>
            </div>
          )}

          {isLive && status && (
            <div className="detail-meta-grid">
              <div><span>Letzter Erfolg</span><strong>{status.last_success_at ? timeAgo(status.last_success_at) : '–'}</strong><small>{formatDateTime(status.last_success_at)}</small></div>
              <div><span>Letzter Lauf</span><strong>{formatDuration(status.last_duration_ms)}</strong><small>{formatDateTime(status.last_run_at)}</small></div>
              <div><span>Einträge</span><strong>{formatNumber(status.item_count)}</strong><small>zuletzt gespeichert</small></div>
              <div><span>Nächster Abruf</span><strong>{status.next_run_at ? formatDateTime(status.next_run_at) : '–'}</strong><small>Intervall {formatPoll(status.poll_seconds)}</small></div>
              <div><span>Fehlversuche</span><strong>{status.consecutive_failures}</strong><small>{status.status === 'ok' ? 'keine Störung' : 'Backoff aktiv'}</small></div>
              <div><span>Datenstand</span><strong>{data.fetched_at ? timeAgo(data.fetched_at) : '–'}</strong><small>{formatDateTime(data.fetched_at)}</small></div>
            </div>
          )}

          {isLive && status?.last_error && (
            <div className="error-box">
              <strong>Letzter Fehler:</strong> {status.last_error}
            </div>
          )}

          {isLive && (
            <>
              <h3 className="detail-subtitle">Kennzahlen</h3>
              <SourceSummary sourceId={source.id} summary={data.summary} data={data.data} />
            </>
          )}

          <h3 className="detail-subtitle">Quellendetails</h3>
          <dl className="kv-grid">
            <div><dt>Kategorie</dt><dd>{categoryLabel(source.category)}</dd></div>
            <div><dt>Typ</dt><dd>{kindLabel(source.kind)}</dd></div>
            <div><dt>Zugang</dt><dd>{authLabel(source.auth)}</dd></div>
            <div><dt>Lizenz</dt><dd>{source.license || '–'}</dd></div>
            {source.poll_seconds > 0 && <div><dt>Abrufintervall</dt><dd>{formatPoll(source.poll_seconds)}</dd></div>}
            {source.notes && <div className="kv-wide"><dt>Hinweis</dt><dd>{source.notes}</dd></div>}
          </dl>
          {source.docs_url && (
            <p className="drawer-link">
              <a href={source.docs_url} target="_blank" rel="noreferrer">
                Dokumentation / Wrapper <ArrowUpRight size={14} />
              </a>
            </p>
          )}

          {data.runs?.length > 0 && (
            <>
              <h3 className="detail-subtitle">Letzte Abrufe</h3>
              <ul className="run-list">
                {data.runs.map((run) => (
                  <li key={run.id} className={run.success ? 'run-ok' : 'run-fail'}>
                    <span className="run-time">{formatDateTime(run.finished_at)}</span>
                    <span>{run.success ? `${formatNumber(run.item_count)} Einträge` : 'Fehlgeschlagen'}</span>
                    <span className="muted">{formatDuration(run.duration_ms)}</span>
                    {run.error && <span className="run-error">{shortText(run.error, 120)}</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </DrawerShell>
  )
}

export function ItemDrawer({ itemId, onClose, onOpenSource }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    if (!itemId) return undefined
    let cancelled = false
    setLoading(true)
    setError('')
    setData(null)
    api
      .item(itemId)
      .then((payload) => {
        if (!cancelled) setData(payload)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Meldung konnte nicht geladen werden.')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [itemId, reloadToken])

  const item = data?.item
  const source = data?.source
  const meta = sourceMeta(item?.source_id)
  const Icon = meta.Icon

  return (
    <DrawerShell
      open={Boolean(itemId)}
      onClose={onClose}
      kicker={item ? `${categoryLabel(item.category)} · ${timeAgo(item.starts_at || item.updated_at)}` : 'Meldung'}
      title={item?.title || 'Meldung wird geladen'}
      footer={
        item && (
          <div className="drawer-actions">
            {source && onOpenSource && (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  onOpenSource(source.id)
                  onClose()
                }}
              >
                Quelle ansehen
              </button>
            )}
            {item.url && (
              <a className="btn btn-ghost" href={item.url} target="_blank" rel="noreferrer">
                Original öffnen <ExternalLink size={15} />
              </a>
            )}
          </div>
        )
      }
    >
      {loading && <div className="loading-block">Meldung wird geladen …</div>}
      {error && (
        <div className="error-box" role="alert">
          {error}{' '}
          <button type="button" className="text-button" onClick={() => setReloadToken((value) => value + 1)}>
            Erneut versuchen
          </button>
        </div>
      )}
      {data && item && (
        <>
          <div className="item-drawer-top">
            <span className={`icon-tile tone-${meta.tone}`}>
              <Icon size={20} />
            </span>
            <div className="item-drawer-badges">
              <SeverityBadge severity={item.severity} dot />
              {source && <span className="badge category-badge">{source.name}</span>}
            </div>
          </div>
          {item.summary && <p className="drawer-description pre-line">{item.summary}</p>}
          <dl className="kv-grid">
            <div><dt>Region</dt><dd><MapPin size={13} /> {item.region || '–'}</dd></div>
            <div><dt>Beginn / Stand</dt><dd><Clock size={13} /> {formatDateTime(item.starts_at || item.updated_at)}</dd></div>
            {item.ends_at && <div><dt>Ende</dt><dd>{formatDateTime(item.ends_at)}</dd></div>}
            {item.lat !== null && item.lat !== undefined && (
              <div><dt>Koordinaten</dt><dd>{formatDecimal(item.lat, 4)}, {formatDecimal(item.lon, 4)}</dd></div>
            )}
            <div><dt>Schweregrad</dt><dd>{severityLabel(item.severity)}</dd></div>
            <div><dt>Quelle</dt><dd>{source?.name || item.source_id}</dd></div>
          </dl>
          {source?.license && (
            <p className="drawer-license">Quelle: {source.publisher || source.name} · {source.license}</p>
          )}
          <details className="json-details">
            <summary>Rohdaten anzeigen</summary>
            <pre>{JSON.stringify(item.raw || {}, null, 2)}</pre>
          </details>
        </>
      )}
    </DrawerShell>
  )
}
