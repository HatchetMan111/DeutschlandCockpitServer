import { useState } from 'react'
import { ArrowUpRight, Clock, RefreshCw, Server } from 'lucide-react'
import { api } from '../api.js'
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  formatPoll,
  timeAgo,
} from '../format.js'
import { sourceMeta } from '../sourceMeta.js'
import { StatusBadge } from '../components/Badges.jsx'

export default function SourcesPage({
  overview,
  loading,
  error,
  offline,
  onReload,
  onRetry,
  onOpenSource,
}) {
  const [busy, setBusy] = useState({})
  const [messages, setMessages] = useState({})

  if (!overview) {
    if (loading && !error && !offline) {
      return (
        <div className="page-shell">
          <div className="loading-block large">Quellenstatus wird geladen …</div>
        </div>
      )
    }
    return (
      <div className="page-shell">
        <div className="empty-state">
          <strong>{offline ? 'Keine Verbindung zum Server.' : 'Quellenstatus konnte nicht geladen werden.'}</strong>
          <span>
            {offline
              ? 'Der Quellenstatus braucht eine Verbindung zum Server.'
              : error || 'Bitte erneut versuchen.'}
          </span>
          <button type="button" className="btn btn-primary" onClick={onRetry}>
            <RefreshCw size={14} aria-hidden="true" /> Erneut laden
          </button>
        </div>
      </div>
    )
  }
  const sources = overview.sources || []
  const live = overview.live || {}

  const refresh = async (sourceId) => {
    setBusy((current) => ({ ...current, [sourceId]: true }))
    setMessages((current) => ({ ...current, [sourceId]: null }))
    try {
      const result = await api.refresh(sourceId)
      if (result.ok) {
        setMessages((current) => ({
          ...current,
          [sourceId]: {
            type: 'ok',
            text: `Aktualisiert: ${formatNumber(result.item_count)} Einträge in ${formatDuration(result.duration_ms)}.`,
          },
        }))
      } else {
        setMessages((current) => ({
          ...current,
          [sourceId]: { type: 'error', text: result.error || 'Abruf fehlgeschlagen.' },
        }))
      }
      await onReload?.()
    } catch (error) {
      const text =
        error.status === 429
          ? `Bitte kurz warten – nächster manueller Abruf in ${error.retryAfter || 30} s möglich.`
          : error.status === 409
            ? 'Für diese Quelle läuft bereits ein Abruf.'
            : error.message || 'Abruf fehlgeschlagen.'
      setMessages((current) => ({ ...current, [sourceId]: { type: 'error', text } }))
      await onReload?.()
    } finally {
      setBusy((current) => ({ ...current, [sourceId]: false }))
    }
  }

  return (
    <div className="page-shell">
      <div className="section-head">
        <div>
          <span className="eyebrow">Betrieb · Scheduler</span>
          <h2>Quellenstatus</h2>
          <p className="section-sub">
            Letzter Abruf, Fehler, Laufzeit und nächster Termin jeder Live-Quelle. Manuelle Abrufe
            sind pro Quelle auf ein Intervall begrenzt.
          </p>
        </div>
        <div className="section-note">
          <Server size={14} /> {live.total || 0} Live-Quellen · {live.ok || 0} aktuell
        </div>
      </div>

      <section className="status-summary" aria-label="Quellenübersicht">
        <div className="status-tile ok"><strong>{live.ok || 0}</strong><span>Aktuell</span></div>
        <div className="status-tile warn"><strong>{live.stale || 0}</strong><span>Veraltet</span></div>
        <div className="status-tile bad"><strong>{live.failing || 0}</strong><span>Fehler</span></div>
        <div className="status-tile pending"><strong>{live.pending || 0}</strong><span>Wartet</span></div>
      </section>

      <div className="refresh-info">
        <div className="refresh-info-title">
          <RefreshCw size={15} aria-hidden="true" /> So aktualisieren sich die Daten
        </div>
        <ul>
          <li>
            <strong>Automatisch:</strong> Der Scheduler ruft jede Live-Quelle im eigenen Intervall
            neu ab (2–15 Min., Feiertage alle 6 Std.).
          </li>
          <li>
            <strong>Live in der Oberfläche:</strong> Neue Datenstände kommen per SSE sofort an;
            zusätzlich lädt die UI alle 60 Sekunden nach.
          </li>
          <li>
            <strong>Manuell:</strong> „Jetzt aktualisieren“ stößt einen Abruf an – pro Quelle mit
            30 Sekunden Cooldown. Nach Fehlern greift Backoff bis 1 Stunde.
          </li>
        </ul>
      </div>

      <section className="status-list">
        {sources.map((source) => {
          const meta = sourceMeta(source.id)
          const Icon = meta.Icon
          const isBusy = Boolean(busy[source.id])
          const message = messages[source.id]
          return (
            <article className="status-card" key={source.id}>
              <header className="status-card-head">
                <span className={`icon-tile tone-${meta.tone}`}>
                  <Icon size={20} aria-hidden="true" />
                </span>
                <div className="status-title">
                  <h3>{source.name}</h3>
                  <span>{source.publisher}</span>
                </div>
                <StatusBadge status={source.status} />
              </header>
              <div className="status-grid">
                <div>
                  <span>Letzter Erfolg</span>
                  <strong>{source.last_success_at ? timeAgo(source.last_success_at) : '–'}</strong>
                  <small>{source.last_success_at ? formatDateTime(source.last_success_at) : 'noch kein erfolgreicher Abruf'}</small>
                </div>
                <div>
                  <span>Letzter Lauf</span>
                  <strong>{formatDuration(source.last_duration_ms)}</strong>
                  <small>{source.last_run_at ? formatDateTime(source.last_run_at) : '–'}</small>
                </div>
                <div>
                  <span>Einträge</span>
                  <strong>{formatNumber(source.item_count)}</strong>
                  <small>Intervall {formatPoll(source.poll_seconds)}</small>
                </div>
                <div>
                  <span>Nächster Abruf</span>
                  <strong>{source.next_run_at ? formatDateTime(source.next_run_at) : '–'}</strong>
                  <small><Clock size={12} /> automatisch</small>
                </div>
                <div>
                  <span>Fehlversuche</span>
                  <strong>{source.consecutive_failures}</strong>
                  <small>{source.consecutive_failures ? 'Backoff aktiv' : 'stabil'}</small>
                </div>
              </div>
              {source.last_error && (
                <div className="error-box">
                  <strong>Letzter Fehler:</strong> {source.last_error}
                </div>
              )}
              {message && (
                <div className={`inline-message ${message.type}`}>{message.text}</div>
              )}
              <footer className="status-card-foot">
                <span className="freshness">
                  {source.summary && Object.keys(source.summary).length > 0
                    ? 'Kennzahlen vorhanden'
                    : source.status === 'pending'
                      ? 'Erster Abruf steht aus'
                      : 'Keine Kennzahlen'}
                </span>
                <div className="card-actions">
                  <button type="button" className="text-button" onClick={() => onOpenSource(source.id)}>
                    Details <ArrowUpRight size={14} />
                  </button>
                  <button
                    type="button"
                    className="btn btn-small btn-primary"
                    onClick={() => refresh(source.id)}
                    disabled={isBusy || offline}
                    title={offline ? 'Keine Verbindung zum Server' : 'Quelle sofort aktualisieren'}
                  >
                    <RefreshCw size={14} className={isBusy ? 'spin' : ''} />
                    {isBusy ? 'Aktualisiert …' : 'Jetzt aktualisieren'}
                  </button>
                </div>
              </footer>
            </article>
          )
        })}
      </section>

      <p className="page-footnote">
        Der Scheduler verteilt Abrufe mit Jitter und begrenzter Parallelität. Nach Fehlern erhöht
        sich der Abstand automatisch (Backoff bis 1 Stunde). Alte Daten bleiben bei einem Fehler
        erhalten und werden als veraltet markiert.
      </p>
    </div>
  )
}
