import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  Database,
  KeyRound,
  LayoutDashboard,
  List,
  Map as MapIcon,
  RefreshCw,
} from 'lucide-react'
import { api } from './api.js'
import { timeAgo } from './format.js'
import Overview from './pages/Overview.jsx'
import MapPage from './pages/MapPage.jsx'
import FeedPage from './pages/FeedPage.jsx'
import CatalogPage from './pages/CatalogPage.jsx'
import SourcesPage from './pages/SourcesPage.jsx'
import KeysPage from './pages/KeysPage.jsx'
import { ItemDrawer, SourceDrawer } from './components/Drawers.jsx'

const ROUTES = [
  { id: 'lagebild', label: 'Lagebild', Icon: LayoutDashboard },
  { id: 'karte', label: 'Karte', Icon: MapIcon },
  { id: 'meldungen', label: 'Meldungen', Icon: List },
  { id: 'katalog', label: 'Datenkatalog', Icon: Database },
  { id: 'quellen', label: 'Quellen', Icon: Activity },
  { id: 'keys', label: 'API-Keys', Icon: KeyRound },
]

function routeFromHash() {
  const raw = window.location.hash.replace(/^#\/?/, '').split('?')[0]
  return ROUTES.some((entry) => entry.id === raw) ? raw : 'lagebild'
}

export default function App() {
  const [route, setRoute] = useState(routeFromHash)
  const [overview, setOverview] = useState(null)
  const [catalog, setCatalog] = useState(null)
  const [overviewLoading, setOverviewLoading] = useState(true)
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [globalError, setGlobalError] = useState('')
  const [sseState, setSseState] = useState('connecting')
  const [lastEventAt, setLastEventAt] = useState(null)
  const [dataVersion, setDataVersion] = useState(0)
  const [selectedSourceId, setSelectedSourceId] = useState(null)
  const [selectedItemId, setSelectedItemId] = useState(null)
  const [feedPreset, setFeedPreset] = useState(null)
  const refreshTimer = useRef(null)

  useEffect(() => {
    const onHash = () => setRoute(routeFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const loadOverview = useCallback(async () => {
    try {
      const data = await api.overview()
      setOverview(data)
      setGlobalError('')
    } catch (error) {
      setGlobalError(error.message || 'API nicht erreichbar.')
    } finally {
      setOverviewLoading(false)
    }
  }, [])

  const loadCatalog = useCallback(async () => {
    setCatalogLoading(true)
    try {
      const data = await api.catalog()
      setCatalog(data)
    } catch (error) {
      setGlobalError(error.message || 'Katalog nicht erreichbar.')
    } finally {
      setCatalogLoading(false)
    }
  }, [])

  const scheduleRefresh = useCallback(() => {
    if (refreshTimer.current) clearTimeout(refreshTimer.current)
    refreshTimer.current = setTimeout(() => {
      setDataVersion((value) => value + 1)
      loadOverview()
      loadCatalog()
    }, 650)
  }, [loadOverview, loadCatalog])

  useEffect(() => {
    loadOverview()
    loadCatalog()
    const poll = window.setInterval(() => {
      loadOverview()
    }, 60000)

    let source = null
    try {
      source = new EventSource('/api/stream')
      source.onopen = () => setSseState('live')
      source.onerror = () => setSseState('reconnecting')
      source.addEventListener('hello', () => setSseState('live'))
      source.addEventListener('source_updated', (event) => {
        setSseState('live')
        setLastEventAt(new Date())
        let payload = {}
        try {
          payload = JSON.parse(event.data || '{}')
        } catch {
          payload = {}
        }
        if (payload.source_id) {
          setOverview((current) => {
            if (!current) return current
            return {
              ...current,
              sources: current.sources.map((entry) =>
                entry.id === payload.source_id && payload.ok === false
                  ? { ...entry, last_error: payload.error || entry.last_error }
                  : entry,
              ),
            }
          })
        }
        scheduleRefresh()
      })
    } catch {
      setSseState('reconnecting')
    }

    return () => {
      window.clearInterval(poll)
      if (refreshTimer.current) clearTimeout(refreshTimer.current)
      if (source) source.close()
    }
  }, [loadOverview, loadCatalog, scheduleRefresh])

  const openSource = useCallback((sourceId) => {
    setSelectedItemId(null)
    setSelectedSourceId(sourceId)
  }, [])
  const openItem = useCallback((itemId) => {
    setSelectedSourceId(null)
    setSelectedItemId(itemId)
  }, [])
  const openFeed = useCallback((filter = {}) => {
    setFeedPreset({ ...filter, nonce: Date.now() })
    setSelectedSourceId(null)
    setSelectedItemId(null)
    if (window.location.hash !== '#/meldungen') {
      window.location.hash = '#/meldungen'
    }
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }, [])
  const closeSource = useCallback(() => setSelectedSourceId(null), [])
  const closeItem = useCallback(() => setSelectedItemId(null), [])

  const live = overview?.live || {}
  const connectionLabel =
    sseState === 'live' ? 'Live' : sseState === 'connecting' ? 'Verbinde …' : 'Polling'

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href="#/lagebild" aria-label="Deutschland Cockpit Startseite">
            <span className="brand-mark" aria-hidden="true">
              <i /><i /><i />
            </span>
            <span className="brand-copy">
              <strong>Deutschland Cockpit</strong>
              <small>Live-Lagebild &amp; Datenkatalog</small>
            </span>
          </a>
          <nav className="desktop-nav" aria-label="Hauptnavigation">
            {ROUTES.map(({ id, label, Icon }) => (
              <a
                key={id}
                href={`#/${id}`}
                className={route === id ? 'active' : ''}
                aria-current={route === id ? 'page' : undefined}
              >
                <Icon size={16} aria-hidden="true" />
                {label}
              </a>
            ))}
          </nav>
          <div className="topbar-right">
            <span className={`connection-pill sse-${sseState}`} title={lastEventAt ? `Letztes Ereignis ${timeAgo(lastEventAt)}` : 'Echtzeit-Verbindung'}>
              <span className="connection-dot" aria-hidden="true" />
              {connectionLabel}
            </span>
          </div>
        </div>
      </header>

      <main className="main">
        {globalError && (
          <div className="global-error page-shell">
            <span>{globalError}</span>
            <button type="button" className="btn btn-small btn-ghost" onClick={() => { loadOverview(); loadCatalog() }}>
              <RefreshCw size={14} /> Erneut laden
            </button>
          </div>
        )}

        {route === 'lagebild' && (
          <Overview
            overview={overview}
            loading={overviewLoading}
            onOpenSource={openSource}
            onOpenFeed={openFeed}
            onOpenItem={openItem}
          />
        )}
        {route === 'karte' && <MapPage dataVersion={dataVersion} onOpenItem={openItem} />}
        {route === 'meldungen' && (
          <FeedPage
            overview={overview}
            dataVersion={dataVersion}
            preset={feedPreset}
            onOpenItem={openItem}
          />
        )}
        {route === 'katalog' && (
          <CatalogPage
            catalog={catalog}
            loading={catalogLoading}
            onOpenSource={openSource}
            onOpenFeed={openFeed}
          />
        )}
        {route === 'quellen' && (
          <SourcesPage overview={overview} onReload={loadOverview} onOpenSource={openSource} />
        )}
        {route === 'keys' && (
          <KeysPage
            onChanged={() => {
              loadCatalog()
              loadOverview()
            }}
          />
        )}

        <footer className="site-footer">
          <span>Deutschland Cockpit {overview?.version ? `v${overview.version}` : ''}</span>
          <span>
            Daten: öffentliche Quellen · Katalog: bundesAPI/deutschland ·{' '}
            {overview?.generated_at ? `Stand ${timeAgo(overview.generated_at)}` : 'wird geladen'}
          </span>
        </footer>
      </main>

      <nav className="bottom-nav" aria-label="Navigation mobil">
        {ROUTES.map(({ id, label, Icon }) => (
          <a
            key={id}
            href={`#/${id}`}
            className={route === id ? 'active' : ''}
            aria-current={route === id ? 'page' : undefined}
          >
            <Icon size={20} aria-hidden="true" />
            <span>{label === 'Datenkatalog' ? 'Katalog' : label}</span>          </a>
        ))}
      </nav>

      <SourceDrawer sourceId={selectedSourceId} onClose={closeSource} onOpenFeed={openFeed} />
      <ItemDrawer itemId={selectedItemId} onClose={closeItem} onOpenSource={openSource} />
    </div>
  )
}
