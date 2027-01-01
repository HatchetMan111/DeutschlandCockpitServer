import { useMemo, useState } from 'react'
import { ArrowUpRight, BookOpen, Database, ExternalLink, KeyRound, RotateCcw, Search } from 'lucide-react'
import {
  CATEGORY_LABELS,
  KIND_LABELS,
  authLabel,
  categoryLabel,
  formatNumber,
  formatPoll,
  shortText,
  timeAgo,
} from '../format.js'
import { CATEGORY_ICONS, sourceMeta } from '../sourceMeta.js'
import { AuthBadge, CategoryBadge, KindBadge, StatusBadge } from '../components/Badges.jsx'

const KIND_TONES = {
  live: 'green',
  lookup: 'blue',
  dataset: 'violet',
  key_required: 'amber',
  unavailable: 'slate',
}

const KIND_ORDER = ['live', 'lookup', 'key_required', 'dataset', 'unavailable']

function CatalogCard({ source, onOpenSource, onOpenFeed }) {
  const meta = sourceMeta(source.id)
  const Icon = source.is_live ? meta.Icon : CATEGORY_ICONS[source.category] || Database
  const tone = source.is_live ? meta.tone : KIND_TONES[source.kind] || 'slate'
  return (
    <article className="catalog-card">
      <header className="catalog-card-head">
        <span className={`icon-tile tone-${tone}`}>
          <Icon size={19} aria-hidden="true" />
        </span>
        <div className="catalog-badges">
          <CategoryBadge category={source.category} />
          <KindBadge kind={source.kind} />
          {source.key_required && (
            <span className={`badge key-badge ${source.key_configured ? 'configured' : 'missing'}`}>
              <KeyRound size={12} aria-hidden="true" />
              {source.key_configured ? 'Key hinterlegt' : 'Key fehlt'}
            </span>
          )}
        </div>
        {source.is_live && <StatusBadge status={source.status} />}
      </header>
      <h3>{source.name}</h3>
      <p className="catalog-publisher">{source.publisher || 'Herausgeber unbekannt'}</p>
      <p className="catalog-description">{source.description}</p>
      {source.notes && <p className="catalog-notes">{shortText(source.notes, 150)}</p>}
      <dl className="catalog-meta">
        <div><dt>Zugang</dt><dd><AuthBadge auth={source.auth} /></dd></div>
        <div><dt>Lizenz</dt><dd>{source.license || '–'}</dd></div>
        {source.is_live && (
          <>
            <div><dt>Abruf</dt><dd>{formatPoll(source.poll_seconds)}</dd></div>
            <div>
              <dt>Daten</dt>
              <dd>
                {source.item_count ? `${formatNumber(source.item_count)} Einträge` : 'Kennzahlen'}
                {source.last_success_at ? ` · ${timeAgo(source.last_success_at)}` : ' · noch kein Abruf'}
              </dd>
            </div>
          </>
        )}
      </dl>
      <footer className="catalog-card-foot">
        <div className="catalog-links">
          {source.docs_url && (
            <a href={source.docs_url} target="_blank" rel="noreferrer" title="Dokumentation / Wrapper">
              <BookOpen size={14} /> Doku
            </a>
          )}
          {source.upstream_url && (
            <a href={source.upstream_url} target="_blank" rel="noreferrer" title="Upstream-Quelle">
              <ExternalLink size={14} /> Quelle
            </a>
          )}
        </div>
        <div className="card-actions">
          {source.is_live && (source.feed_item_count || 0) > 0 && onOpenFeed && (
            <button type="button" className="text-button" onClick={() => onOpenFeed(source.id)}>
              Meldungen
            </button>
          )}
          {source.key_required && (
            <a className="text-button" href="#/keys">
              <KeyRound size={14} /> {source.key_configured ? 'Key verwalten' : 'Key setzen'}
            </a>
          )}
          <button type="button" className="text-button" onClick={() => onOpenSource(source.id)}>
            Details <ArrowUpRight size={14} />
          </button>
        </div>
      </footer>
    </article>
  )
}

export default function CatalogPage({
  catalog,
  loading,
  error,
  offline,
  onRetry,
  onOpenSource,
  onOpenFeed,
}) {
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('')
  const [category, setCategory] = useState('')

  const sources = catalog?.sources || []
  const counts = catalog?.counts || {}
  const categories = catalog?.categories || []
  const keySources = sources.filter((source) => source.key_required)
  const configuredKeys = keySources.filter((source) => source.key_configured).length

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return sources.filter((source) => {
      if (kind && source.kind !== kind) return false
      if (category && source.category !== category) return false
      if (needle) {
        const haystack = `${source.id} ${source.name} ${source.description} ${source.publisher} ${source.notes}`.toLowerCase()
        if (!haystack.includes(needle)) return false
      }
      return true
    })
  }, [sources, query, kind, category])

  const hasFilters = Boolean(query || kind || category)
  const reset = () => {
    setQuery('')
    setKind('')
    setCategory('')
  }

  return (
    <div className="page-shell">
      <div className="section-head">
        <div>
          <span className="eyebrow">Datenkatalog · bundesAPI/deutschland</span>
          <h2>Quellenlandschaft Deutschland</h2>
          <p className="section-sub">
            Alle Core- und Extra-Quellen aus <code>bundesAPI/deutschland</code> – inklusive solcher,
            die einen API-Key brauchen, nur als Datensatz vorliegen oder nicht mehr verfügbar sind.
          </p>
        </div>
        <div className="section-note">
          {catalog ? `${filtered.length} von ${counts.total || sources.length} Quellen` : 'Katalog wird geladen'}
        </div>
      </div>

      {catalog && (
        <>
          <div className="catalog-summary">
            <button type="button" className={`kind-chip ${kind === '' ? 'active' : ''}`} onClick={() => setKind('')}>
              Alle <strong>{counts.total ?? sources.length}</strong>
            </button>
            {KIND_ORDER.map((entry) => (
              <button
                key={entry}
                type="button"
                className={`kind-chip kind-chip-${entry} ${kind === entry ? 'active' : ''}`}
                onClick={() => setKind(kind === entry ? '' : entry)}
              >
                {KIND_LABELS[entry]} <strong>{counts[entry] ?? 0}</strong>
              </button>
            ))}
            <a className="kind-chip key-chip" href="#/keys">
              <KeyRound size={14} aria-hidden="true" /> API-Keys <strong>{configuredKeys}/{keySources.length}</strong>
            </a>
          </div>

          <div className="filter-card">
            <div className="filter-head">
              <span className="filter-title"><Database size={15} aria-hidden="true" /> Katalog durchsuchen</span>
              {hasFilters && (
                <button type="button" className="text-button" onClick={reset}>
                  <RotateCcw size={14} aria-hidden="true" /> Zurücksetzen
                </button>
              )}
            </div>
            <div className="filter-grid catalog-filter-grid">
              <label className="filter-field filter-search">
                <span>Suche</span>
                <div className="input-with-icon">
                  <Search size={16} aria-hidden="true" />
                  <input
                    type="search"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="Quelle, Herausgeber, Stichwort …"
                  />
                </div>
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
                <span>Typ</span>
                <select value={kind} onChange={(event) => setKind(event.target.value)}>
                  <option value="">Alle Typen</option>
                  {KIND_ORDER.map((entry) => (
                    <option key={entry} value={entry}>{KIND_LABELS[entry]}</option>
                  ))}
                </select>
              </label>
            </div>
          </div>
        </>
      )}

      {loading && !catalog && <div className="loading-block">Katalog wird geladen …</div>}

      {!loading && !catalog && (
        <div className="empty-state">
          <strong>{offline ? 'Keine Verbindung zum Server.' : 'Katalog konnte nicht geladen werden.'}</strong>
          <span>
            {offline
              ? 'Die Quellenliste braucht eine Verbindung zum Server.'
              : error || 'Bitte erneut versuchen.'}
          </span>
          <button type="button" className="btn btn-primary" onClick={onRetry}>
            <RotateCcw size={14} aria-hidden="true" /> Erneut laden
          </button>
        </div>
      )}

      {catalog && !loading && filtered.length === 0 && (
        <div className="empty-state">
          <strong>Keine Quellen für diese Auswahl.</strong>
          <span>Passe Suche oder Filter an.</span>
          {hasFilters && <button type="button" className="btn btn-primary" onClick={reset}>Filter zurücksetzen</button>}
        </div>
      )}

      {catalog && (
        <section className="catalog-grid">
          {filtered.map((source) => (
            <CatalogCard
              key={source.id}
              source={source}
              onOpenSource={onOpenSource}
              onOpenFeed={onOpenFeed}
            />
          ))}
        </section>
      )}

      <p className="page-footnote">
        Der Katalog beschreibt die Quellen; Lizenzen und Nutzungsbedingungen der Daten liegen beim
        jeweiligen Herausgeber. Live-Quellen werden nur temporär gecacht und mit Quellenangabe
        dargestellt. Stand des bundesAPI-Referenzpakets: Version 0.4.2 (August 2025).
      </p>
    </div>
  )
}
