import { useEffect, useMemo, useState } from 'react'
import { ChevronRight, Filter, RefreshCw, RotateCcw, Search } from 'lucide-react'
import { api } from '../api.js'
import {
  CATEGORY_LABELS,
  CATEGORY_ORDER,
  SEVERITIES,
  SEVERITY_LABELS,
  STATE_NAMES,
  categoryLabel,
  formatDateTime,
  shortText,
  timeAgo,
} from '../format.js'
import { sourceMeta } from '../sourceMeta.js'
import { SeverityBadge } from '../components/Badges.jsx'

function FeedRow({ item, onOpenItem }) {
  const meta = sourceMeta(item.source_id)
  const Icon = meta.Icon
  return (
    <li>
      <button type="button" className="feed-item" onClick={() => onOpenItem(item.id)}>
        <span className={`feed-severity-bar severity-${item.severity}`} aria-hidden="true" />
        <span className="feed-body">
          <span className="feed-top">
            <span className="feed-source">
              <span className={`mini-icon tone-${meta.tone}`}><Icon size={13} aria-hidden="true" /></span>
              {meta.short}
            </span>
            <SeverityBadge severity={item.severity} dot />
            <span className="feed-category">{categoryLabel(item.category)}</span>
            <span className="feed-time">{timeAgo(item.starts_at || item.updated_at)}</span>
          </span>
          <strong className="feed-title">{item.title}</strong>
          {item.summary && <span className="feed-summary">{shortText(item.summary, 220)}</span>}
          <span className="feed-meta">
            <span>{item.region || 'Deutschland'}</span>
            <span>{formatDateTime(item.starts_at || item.updated_at)}</span>
          </span>
        </span>
        <ChevronRight size={18} className="feed-chevron" aria-hidden="true" />
      </button>
    </li>
  )
}

export default function FeedPage({ overview, dataVersion, preset, onOpenItem }) {
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [source, setSource] = useState('')
  const [category, setCategory] = useState('')
  const [state, setState] = useState('')
  const [severity, setSeverity] = useState('')
  const [sort, setSort] = useState('severity')
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    if (!preset) return
    setSource(preset.source || '')
    setCategory(preset.category || '')
    setQuery(preset.q || '')
    setSeverity(preset.severity || '')
    setState(preset.state || '')
  }, [preset])

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 300)
    return () => clearTimeout(timer)
  }, [query])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .items({
        source,
        category,
        state,
        severity,
        q: debouncedQuery,
        sort,
        limit: 500,
      })
      .then((data) => {
        if (cancelled) return
        setItems(data.items || [])
        setTotal(data.total || 0)
      })
      .catch((err) => {
        if (cancelled) return
        setError(err.message || 'Meldungen konnten nicht geladen werden.')
        setItems([])
        setTotal(0)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [dataVersion, reloadToken, debouncedQuery, source, category, state, severity, sort])

  const liveSources = overview?.sources || []
  const categories = useMemo(() => {
    const present = new Set(liveSources.map((entry) => entry.category))
    return CATEGORY_ORDER.filter((entry) => present.has(entry))
  }, [liveSources])
  const hasFilters = Boolean(query || source || category || state || severity)

  const resetFilters = () => {
    setQuery('')
    setSource('')
    setCategory('')
    setState('')
    setSeverity('')
    setSort('severity')
  }

  return (
    <div className="page-shell">
      <div className="section-head">
        <div>
          <span className="eyebrow">Meldungsstrom</span>
          <h2>Alle Meldungen</h2>
          <p className="section-sub">
            Warnungen, Verkehrsmeldungen, Produktwarnungen, Nachrichten und Reisewarnungen aus allen
            Live-Quellen – durchsuchbar und filterbar.
          </p>
        </div>
        <div className="section-note">
          {loading ? <><RefreshCw size={14} className="spin" /> lädt …</> : <>{items.length} von {total} Meldungen</>}
        </div>
      </div>

      <div className="filter-card">
        <div className="filter-head">
          <span className="filter-title"><Filter size={15} /> Filter</span>
          {hasFilters && (
            <button type="button" className="text-button" onClick={resetFilters}>
              <RotateCcw size={14} /> Zurücksetzen
            </button>
          )}
        </div>
        <div className="filter-grid">
          <label className="filter-field filter-search">
            <span>Suche</span>
            <div className="input-with-icon">
              <Search size={16} aria-hidden="true" />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Titel, Region, Stichwort …"
                aria-label="Meldungen durchsuchen"
              />
            </div>
          </label>
          <label className="filter-field">
            <span>Quelle</span>
            <select value={source} onChange={(event) => setSource(event.target.value)}>
              <option value="">Alle Quellen</option>
              {liveSources.map((entry) => (
                <option key={entry.id} value={entry.id}>{entry.name}</option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>Kategorie</span>
            <select value={category} onChange={(event) => setCategory(event.target.value)}>
              <option value="">Alle Kategorien</option>
              {categories.map((entry) => (
                <option key={entry} value={entry}>{CATEGORY_LABELS[entry] || entry}</option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>Bundesland / Region</span>
            <select value={state} onChange={(event) => setState(event.target.value)}>
              <option value="">Alle Regionen</option>
              {STATE_NAMES.map((name) => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>Schweregrad</span>
            <select value={severity} onChange={(event) => setSeverity(event.target.value)}>
              <option value="">Alle Stufen</option>
              {SEVERITIES.map((entry) => (
                <option key={entry} value={entry}>{SEVERITY_LABELS[entry]}</option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>Sortierung</span>
            <select value={sort} onChange={(event) => setSort(event.target.value)}>
              <option value="severity">Wichtigste zuerst</option>
              <option value="recent">Neueste zuerst</option>
            </select>
          </label>
        </div>
      </div>

      {error && (
        <div className="error-box">
          {error}{' '}
          <button type="button" className="text-button" onClick={() => setReloadToken((value) => value + 1)}>
            Erneut laden
          </button>
        </div>
      )}

      {loading && items.length === 0 && (
        <div className="loading-block">Meldungen werden geladen …</div>
      )}

      {!loading && !error && items.length === 0 && (
        <div className="empty-state">
          <strong>Keine Meldungen für diese Filter.</strong>
          <span>Setze die Filter zurück oder wähle eine andere Quelle.</span>
          {hasFilters && (
            <button type="button" className="btn btn-primary" onClick={resetFilters}>
              Filter zurücksetzen
            </button>
          )}
        </div>
      )}

      {items.length > 0 && (
        <>
          <ul className="feed-list">
            {items.map((item) => (
              <FeedRow key={item.id} item={item} onOpenItem={onOpenItem} />
            ))}
          </ul>
          {total > items.length && (
            <p className="list-note">
              Angezeigt werden die wichtigsten {items.length} von {total} Meldungen. Grenze die
              Filter ein, um weitere Treffer zu sehen.
            </p>
          )}
          {items.length === 0 && !loading && (
            <p className="list-note">Keine Treffer.</p>
          )}
        </>
      )}
    </div>
  )
}
