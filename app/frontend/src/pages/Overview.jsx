import { useEffect, useState } from 'react'
import {
  ArrowUpRight,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Clock,
  Database,
  Radio,
  RefreshCw,
  Waves,
  Zap,
} from 'lucide-react'
import { api } from '../api.js'
import {
  formatDate,
  formatDecimal,
  formatMw,
  formatNumber,
  formatPercent,
  formatTime,
  relativeDay,
  shortText,
  timeAgo,
} from '../format.js'
import { sourceMeta } from '../sourceMeta.js'
import { StatusBadge } from '../components/Badges.jsx'
import { MixBar } from '../components/Charts.jsx'

const HEADLINE_PAGE_SIZE = 500

function HeadlineList({ items, sourceId, totalCount, onOpenItem, emptyText = 'Keine aktiven Meldungen.' }) {
  const [extraItems, setExtraItems] = useState(null)
  const [remoteTotal, setRemoteTotal] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setExtraItems(null)
    setRemoteTotal(null)
    setError('')
  }, [sourceId])

  const baseItems = items || []
  if (!baseItems.length) return <p className="muted small">{emptyText}</p>

  const displayed = extraItems ?? baseItems
  const total = remoteTotal ?? Math.max(Number(totalCount) || 0, displayed.length)
  const hasMore = Boolean(sourceId) && total > displayed.length

  const load = async (offset) => {
    if (!sourceId || loading) return
    setLoading(true)
    setError('')
    try {
      const data = await api.items({
        source: sourceId,
        limit: HEADLINE_PAGE_SIZE,
        offset,
        sort: 'severity',
      })
      const next = data.items || []
      setRemoteTotal(Number(data.total) || 0)
      setExtraItems((current) => {
        if (offset === 0) return next
        const merged = [...(current || []), ...next]
        const seen = new Set()
        return merged.filter((item) => {
          if (seen.has(item.id)) return false
          seen.add(item.id)
          return true
        })
      })
    } catch (err) {
      setError(err.message || 'Meldungen konnten nicht geladen werden.')
    } finally {
      setLoading(false)
    }
  }

  const collapse = () => {
    setExtraItems(null)
    setRemoteTotal(null)
    setError('')
  }

  return (
    <>
      <ul className={`headline-list ${extraItems !== null ? 'expanded' : ''}`}>
        {displayed.map((item) => (
          <li key={item.id}>
            <button type="button" className="headline-button" onClick={() => onOpenItem(item.id)}>
              <span className={`severity-pin severity-${item.severity}`} aria-hidden="true" />
              <span className="headline-copy">
                <strong>{item.title}</strong>
                <span className="headline-meta">
                  {item.region}
                  {item.starts_at ? ` · ${timeAgo(item.starts_at)}` : ''}
                </span>
              </span>
              <ChevronRight size={15} className="headline-chevron" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
      {error && <div className="inline-message error">{error}</div>}
      {(hasMore || extraItems !== null) && (
        <div className="headline-actions">
          {hasMore && (
            <button
              type="button"
              className="text-button headline-more"
              onClick={() => load(extraItems === null ? 0 : displayed.length)}
              disabled={loading}
              aria-expanded={extraItems !== null}
            >
              {loading ? <RefreshCw size={14} className="spin" /> : <ChevronDown size={14} />}
              {loading
                ? 'Meldungen werden geladen …'
                : extraItems === null
                  ? `Alle ${total} Meldungen anzeigen`
                  : `Weitere ${Math.min(HEADLINE_PAGE_SIZE, total - displayed.length)} Meldungen laden`}
            </button>
          )}
          {extraItems !== null && (
            <button type="button" className="text-button" onClick={collapse}>
              <ChevronUp size={14} /> Weniger anzeigen
            </button>
          )}
        </div>
      )}
    </>
  )
}

function MetricBig({ value, label, hint, tone = '' }) {
  return (
    <div className={`metric-big ${tone}`}>
      <strong>{value}</strong>
      <span>{label}</span>
      {hint && <small>{hint}</small>}
    </div>
  )
}

function DwdBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  const bySeverity = summary.by_severity || {}
  const severe = (bySeverity.severe || 0) + (bySeverity.extreme || 0)
  return (
    <>
      <div className="metric-row">
        <MetricBig value={formatNumber(summary.active_count ?? source.item_count)} label="aktive Warnungen" />
        <MetricBig
          value={formatNumber(summary.states_affected)}
          label="Bundesländer betroffen"
          hint={severe ? `${severe} schwere/extreme` : 'überwiegend moderat'}
          tone={severe ? 'danger' : ''}
        />
      </div>
      <HeadlineList items={source.top_items} sourceId={source.id} totalCount={source.feed_item_count ?? source.item_count} onOpenItem={onOpenItem} />
    </>
  )
}

function NinaBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="metric-row">
        <MetricBig value={formatNumber(summary.active_count ?? source.item_count)} label="Bevölkerungsschutz-Warnungen" />
        <div className="channel-list">
          {Object.entries(summary.channels || {}).map(([channel, count]) => (
            <span key={channel} className={`channel-chip ${count > 0 ? 'active' : ''}`}>
              {channel.toUpperCase()} <strong>{count}</strong>
            </span>
          ))}
        </div>
      </div>
      <HeadlineList items={source.top_items} sourceId={source.id} totalCount={source.feed_item_count ?? source.item_count} onOpenItem={onOpenItem} emptyText="Keine aktiven NINA-Meldungen." />
    </>
  )
}

function AutobahnBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="three-stats">
        <div><strong>{formatNumber(summary.warnings)}</strong><span>Verkehrswarnungen</span></div>
        <div><strong>{formatNumber(summary.closures)}</strong><span>Sperrungen</span></div>
        <div><strong>{formatNumber(summary.roadworks)}</strong><span>Baustellen</span></div>
      </div>
      <HeadlineList items={source.top_items} sourceId={source.id} totalCount={source.feed_item_count ?? source.item_count} onOpenItem={onOpenItem} emptyText="Keine Verkehrswarnungen auf den erfassten Autobahnen." />
      <p className="card-footnote">{formatNumber(summary.roads_checked)} Autobahnen geprüft{summary.failed_requests ? ` · ${summary.failed_requests} Teilfehler` : ''}</p>
    </>
  )
}

function SmardBody({ source }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="metric-row">
        <MetricBig value={formatMw(summary.load_mw)} label="Netzlast" hint={summary.timestamp ? `Stand ${formatTime(summary.timestamp)} Uhr` : ''} />
        <MetricBig
          value={formatPercent(summary.renewable_share_pct)}
          label="Erneuerbare an der Last"
          hint={`${formatMw(summary.renewable_mw)} Erzeugung`}
          tone="success"
        />
      </div>
      <MixBar mix={summary.mix || []} />
      <p className="card-footnote">Stündliche SMARD-Auflösung · Erneuerbare = Wind, PV und sonstige Erneuerbare</p>
    </>
  )
}

function PegelBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="metric-row">
        <MetricBig value={formatNumber(summary.stations ?? source.item_count)} label="Messstellen" hint={summary.latest_measurement ? `Stand ${timeAgo(summary.latest_measurement)}` : ''} />
        <div className="pegel-chips">
          <span className="pegel-chip high">Hoch <strong>{summary.high ?? 0}</strong></span>
          <span className="pegel-chip normal">Normal <strong>{summary.normal ?? 0}</strong></span>
          <span className="pegel-chip low">Niedrig <strong>{summary.low ?? 0}</strong></span>
        </div>
      </div>
      {source.top_items?.length > 0 ? (
        <HeadlineList items={source.top_items} sourceId={source.id} totalCount={source.feed_item_count ?? source.item_count} onOpenItem={onOpenItem} />
      ) : (
        <p className="muted small">Derzeit kein Pegel über dem normalen Bereich gemeldet.</p>
      )}
    </>
  )
}

function LebensmittelBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="metric-row">
        <MetricBig value={formatNumber(summary.warnings ?? source.item_count)} label="Produktwarnungen" hint={summary.latest_at ? `Neueste ${timeAgo(summary.latest_at)}` : ''} />
      </div>
      <HeadlineList items={source.top_items} sourceId={source.id} totalCount={source.feed_item_count ?? source.item_count} onOpenItem={onOpenItem} emptyText="Keine aktuellen Produktwarnungen." />
    </>
  )
}

function StrahlenschutzBody({ source }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="metric-row">
        <MetricBig value={`${formatDecimal(summary.average, 3)}`} label="Ø µSv/h" hint={`${formatNumber(summary.stations ?? source.item_count)} Messstellen`} />
        <div className="range-box">
          <span>Spanne</span>
          <strong>{formatDecimal(summary.min, 3)} – {formatDecimal(summary.max, 3)} µSv/h</strong>
          {summary.max_station && <small>Höchster Wert: {shortText(summary.max_station, 32)}</small>}
        </div>
      </div>
      <p className="card-footnote">Ortsdosisleistung (Gamma-ODL) · {summary.measured_at ? `Messung ${timeAgo(summary.measured_at)}` : 'aktueller WFS-Stand'}</p>
    </>
  )
}

function TravelBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="metric-row">
        <MetricBig value={formatNumber(summary.warnings)} label="Reisewarnungen" tone="danger" />
        <MetricBig value={formatNumber(summary.partial_warnings)} label="Teilreisewarnungen" />
      </div>
      <HeadlineList items={source.top_items} sourceId={source.id} totalCount={source.feed_item_count ?? source.item_count} onOpenItem={onOpenItem} />
      <p className="card-footnote">{formatNumber(summary.countries_total)} Länder im Feed geprüft</p>
    </>
  )
}

function TagesschauBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  return (
    <>
      <div className="metric-row">
        <MetricBig value={formatNumber(summary.news ?? source.item_count)} label="Meldungen" hint={summary.latest_at ? `Letzte ${timeAgo(summary.latest_at)}` : ''} />
        <div className="ressort-chips">
          {Object.entries(summary.ressorts || {}).slice(0, 4).map(([name, count]) => (
            <span key={name} className="channel-chip active">{name} <strong>{count}</strong></span>
          ))}
        </div>
      </div>
      <HeadlineList items={source.top_items} sourceId={source.id} totalCount={source.feed_item_count ?? source.item_count} onOpenItem={onOpenItem} />
    </>
  )
}

function FeiertageBody({ source }) {
  const summary = source.summary || {}
  const entries = (summary.next || []).slice(0, 4)
  if (!entries.length) return <p className="muted small">Keine kommenden Feiertage gefunden.</p>
  return (
    <ul className="holiday-list compact">
      {entries.map((entry) => (
        <li key={`${entry.date}-${entry.name}`}>
          <span className="holiday-date"><CalendarDays size={14} /> {formatDate(entry.date)}</span>
          <strong>{entry.name}</strong>
          <span className="muted small">{relativeDay(entry.date)} · {entry.states?.join(', ')}</span>
        </li>
      ))}
    </ul>
  )
}

function SourceBody({ source, onOpenItem }) {
  const summary = source.summary || {}
  if (source.status === 'pending' && Object.keys(summary).length === 0) {
    return (
      <div className="pending-box">
        <RefreshCw size={17} className="spin" aria-hidden="true" />
        <span>Erster Abruf läuft – die Daten erscheinen automatisch.</span>
      </div>
    )
  }
  if (source.status === 'failing' && Object.keys(summary).length === 0) {
    return <div className="error-box">Abruf fehlgeschlagen: {shortText(source.last_error, 160) || 'Unbekannter Fehler'}</div>
  }
  switch (source.id) {
    case 'dwd':
      return <DwdBody source={source} onOpenItem={onOpenItem} />
    case 'nina':
      return <NinaBody source={source} onOpenItem={onOpenItem} />
    case 'autobahn':
      return <AutobahnBody source={source} onOpenItem={onOpenItem} />
    case 'smard':
      return <SmardBody source={source} />
    case 'pegel':
      return <PegelBody source={source} onOpenItem={onOpenItem} />
    case 'lebensmittelwarnung':
      return <LebensmittelBody source={source} onOpenItem={onOpenItem} />
    case 'strahlenschutz':
      return <StrahlenschutzBody source={source} />
    case 'travelwarning':
      return <TravelBody source={source} onOpenItem={onOpenItem} />
    case 'tagesschau':
      return <TagesschauBody source={source} onOpenItem={onOpenItem} />
    case 'feiertage':
      return <FeiertageBody source={source} />
    default:
      return <pre className="mini-json">{JSON.stringify(summary, null, 2)}</pre>
  }
}

function SourceCard({ source, onOpenSource, onOpenFeed, onOpenItem }) {
  const meta = sourceMeta(source.id)
  const Icon = meta.Icon
  const summary = source.summary || {}
  const hasItems = (source.feed_item_count ?? source.item_count ?? 0) > 0
  return (
    <article className={`source-card ${meta.span}`}>
      <header className="source-card-head">
        <span className={`icon-tile tone-${meta.tone}`}>
          <Icon size={20} aria-hidden="true" />
        </span>
        <div className="source-title">
          <h3>{source.name}</h3>
          <span>{source.publisher}</span>
        </div>
        <StatusBadge status={source.status} />
      </header>
      <div className="source-card-body">
        <SourceBody source={source} onOpenItem={onOpenItem} />
      </div>
      <footer className="source-card-foot">
        <span className="freshness">
          {source.last_success_at
            ? `Stand ${timeAgo(source.last_success_at)}${source.status === 'stale' ? ' · veraltet' : ''}`
            : source.status === 'pending'
              ? 'Wartet auf ersten Abruf'
              : source.last_error
                ? 'Letzter Abruf fehlgeschlagen'
                : 'Noch kein Datenstand'}
        </span>
        <div className="card-actions">
          <button type="button" className="text-button" onClick={() => onOpenSource(source.id)}>
            Details <ArrowUpRight size={14} />
          </button>
          {hasItems && (
            <button type="button" className="text-button" onClick={() => onOpenFeed(source.id)}>
              Alle Meldungen <ChevronRight size={14} />
            </button>
          )}
        </div>
      </footer>
    </article>
  )
}

function SignalCard({ icon: Icon, label, value, hint, tone, onClick }) {
  return (
    <button type="button" className={`signal-card tone-${tone}`} onClick={onClick}>
      <span className="signal-icon" aria-hidden="true"><Icon size={18} /></span>
      <span className="signal-copy">
        <span className="signal-label">{label}</span>
        <strong>{value}</strong>
        <span className="signal-hint">{hint}</span>
      </span>
      <ChevronRight size={17} className="signal-chevron" aria-hidden="true" />
    </button>
  )
}

export default function Overview({
  overview,
  loading,
  error,
  offline,
  onRetry,
  onOpenSource,
  onOpenFeed,
  onOpenItem,
}) {
  if (!overview) {
    if (loading && !error && !offline) {
      return (
        <div className="page-shell">
          <div className="loading-block large">Lagebild wird geladen …</div>
        </div>
      )
    }
    return (
      <div className="page-shell">
        <div className="empty-state">
          <strong>{offline ? 'Keine Verbindung zum Server.' : 'Lagebild konnte nicht geladen werden.'}</strong>
          <span>
            {offline
              ? 'Live-Daten brauchen eine Verbindung zum Server. Die Oberfläche lädt automatisch neu, sobald er wieder erreichbar ist.'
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
  const byId = Object.fromEntries(sources.map((source) => [source.id, source]))
  const dwd = byId.dwd?.summary || {}
  const nina = byId.nina?.summary || {}
  const autobahn = byId.autobahn?.summary || {}
  const smard = byId.smard?.summary || {}
  const pegel = byId.pegel?.summary || {}
  const travel = byId.travelwarning?.summary || {}

  return (
    <div className="page-shell">
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow">Lagebild · Deutschland</span>
          <h1>Deutschland auf einen Blick</h1>
          <p>
            Amtliche Warnungen, Verkehr, Stromnetz, Wasserstände und weitere öffentliche Quellen –
            automatisch abgerufen, normalisiert und mit Datenstand versehen.
          </p>
          <div className="hero-meta">
            <span><Radio size={15} /> {overview.live?.ok || 0} von {overview.live?.total || 0} Live-Quellen aktuell</span>
            <span><Clock size={15} /> Datenstand {timeAgo(overview.totals?.last_fetch_at || overview.generated_at)}</span>
            <span><Database size={15} /> {overview.catalog?.total || 0} Quellen im Katalog</span>
          </div>
        </div>
        <div className="hero-mark" aria-hidden="true">
          <div className="hero-mark-rings" />
          <span>DE</span>
          <small>Public Data Live</small>
        </div>
      </section>

      <section className="signal-grid" aria-label="Schnellüberblick">
        <SignalCard
          icon={Zap}
          tone="blue"
          label="Wetterwarnungen"
          value={formatNumber(dwd.active_count)}
          hint={`${formatNumber(dwd.states_affected)} Bundesländer betroffen`}
          onClick={() => onOpenSource('dwd')}
        />
        <SignalCard
          icon={Radio}
          tone="red"
          label="Bevölkerungsschutz"
          value={formatNumber(nina.active_count)}
          hint="Aktive NINA-Meldungen"
          onClick={() => onOpenSource('nina')}
        />
        <SignalCard
          icon={Waves}
          tone="amber"
          label="Verkehrswarnungen"
          value={formatNumber((autobahn.warnings || 0) + (autobahn.closures || 0))}
          hint={`${formatNumber(autobahn.roadworks)} Baustellen erfasst`}
          onClick={() => onOpenSource('autobahn')}
        />
        <SignalCard
          icon={Zap}
          tone="green"
          label="Stromnetz"
          value={formatMw(smard.load_mw)}
          hint={`${formatPercent(smard.renewable_share_pct)} Erneuerbare an der Last`}
          onClick={() => onOpenSource('smard')}
        />
      </section>

      <div className="section-head">
        <div>
          <span className="eyebrow">Live-Quellen</span>
          <h2>Lagebild</h2>
        </div>
        <div className="section-note">
          <span className="legend-dot ok" /> {overview.live?.ok || 0} aktuell
          {overview.live?.stale > 0 && <><span className="legend-dot warn" /> {overview.live.stale} veraltet</>}
          {overview.live?.failing > 0 && <><span className="legend-dot bad" /> {overview.live.failing} Fehler</>}
          {overview.live?.pending > 0 && <><span className="legend-dot pending" /> {overview.live.pending} wartet</>}
        </div>
      </div>

      <section className="source-grid">
        {sources.map((source) => (
          <SourceCard
            key={source.id}
            source={source}
            onOpenSource={onOpenSource}
            onOpenFeed={onOpenFeed}
            onOpenItem={onOpenItem}
          />
        ))}
      </section>

      <p className="page-footnote">
        Alle Angaben ohne Gewähr. Jede Karte zeigt den tatsächlichen Datenstand der Quelle.
        Details, Lizenzen und Rohdaten findest du in der Quellenansicht. Weitere Quellen –
        auch solche mit API-Key oder als Datensatz – stehen im Datenkatalog.
      </p>
    </div>
  )
}
