import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  Database,
  KeyRound,
  LayoutDashboard,
  List,
  Map as MapIcon,
  RefreshCw,
  WifiOff,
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

function routeFromLocation() {
  const hashRoute = window.location.hash.replace(/^#\/?/, '').split('?')[0]
  if (ROUTES.some((entry) => entry.id === hashRoute)) return hashRoute
  // Direkte Pfad-Deep-Links wie /karte funktionieren auch offline über die gecachte Shell.
  const pathRoute = window.location.pathname.replace(/^\/+|\/+$/g, '').split('/')[0]
  if (ROUTES.some((entry) => entry.id === pathRoute)) return pathRoute
  return 'lagebild'
}

export default function App() {
  const [route, setRoute] = useState(routeFromLocation)
  const [overview, setOverview] = useState(null)
  const [catalog, setCatalog] = useState(null)
  const [overviewLoading, setOverviewLoading] = useState(true)
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [globalError, setGlobalError] = useState('')
  const [sseState, setSseState] = useState('connecting')
  const [lastEventAt, setLastEventAt] = useState(null)
  const [dataVersion, setDataVersion] = useState(0)
  const [browserOnline, setBrowserOnline] = useState(() => navigator.onLine !== false)
  const [apiReachable, setApiReachable] = useState(true)
  const [selectedSourceId, setSelectedSourceId] = useState(null)
  const [selectedItemId, setSelectedItemId] = useState(null)
  const [feedPreset, setFeedPreset] = useState(null)
  const refreshTimer = useRef(null)

  const offline = !browserOnline || !apiReachable

  useEffect(() => {
    const onLocation = () => setRoute(routeFromLocation())
    window.addEventListener('hashchange', onLocation)
    window.addEventListener('popstate', onLocation)
    return () => {
      window.removeEventListener('hashchange', onLocation)
      window.removeEventListener('popstate', onLocation)
    }
  }, [])

  const routeMeta = ROUTES.find((entry) => entry.id === route) || ROUTES[0]
  useEffect(() => {
    document.title = `${routeMeta.label} – Deutschland Cockpit`
  }, [routeMeta.label])

  const loadOverview = useCallback(async () => {
    try {
      const data = await api.overview()
      setOverview(data)
      setApiReachable(true)
      setGlobalError('')
    } catch (error) {
      if (error.network) {
        setApiReachable(false)
        setGlobalError('')
      } else {
        setGlobalError(error.message || 'Lagebild konnte nicht geladen werden.')
      }
    } finally {
      setOverviewLoading(false)
    }
  }, [])

  const loadCatalog = useCallback(async () => {
    setCatalogLoading(true)
    try {
      const data = await api.catalog()
      setCatalog(data)
      setApiReachable(true)
    } catch (error) {
      if (error.network) {
        setApiReachable(false)
      } else {
        setGlobalError(error.message || 'Katalog konnte nicht geladen werden.')
      }
    } finally {
      setCatalogLoading(false)
    }
  }, [])

  const reloadAll = useCallback(() => {
    loadOverview()
    loadCatalog()
    setDataVersion((value) => value + 1)
  }, [loadOverview, loadCatalog])

  const scheduleRefresh = useCallback(() => {
    if (refreshTimer.current) clearTimeout(refreshTimer.current)
    refreshTimer.current = setTimeout(() => {
      setDataVersion((value) => value + 1)
      loadOverview()
      loadCatalog()
    }, 650)
  }, [loadOverview, loadCatalog])

  useEffect(() => {
    const onReachable = () => setApiReachable(true)
    const onUnreachable = () => setApiReachable(false)
    const onOnline = () => {
      setBrowserOnline(true)
      setApiReachable(true)
      reloadAll()
    }
    const onOffline = () => setBrowserOnline(false)
    window.addEventListener('dc:api-reachable', onReachable)
    window.addEventListener('dc:api-unreachable', onUnreachable)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    return () => {
      window.removeEventListener('dc:api-reachable', onReachable)
      window.removeEventListener('dc:api-unreachable', onUnreachable)
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [reloadAll])

  useEffect(() => {
    loadOverview()
    loadCatalog()
    const poll = window.setInterval(() => {
      // Polling-Fallback hält neben dem Lagebild auch Meldungsstrom und Karte aktuell.
      loadOverview()
      setDataVersion((value) => value + 1)
    }, 60000)

    let source = null
    try {
      source = new EventSource('/api/stream')
      source.onopen = () => {
        setSseState('live')
        setApiReachable(true)
      }
      source.onerror = () => setSseState('reconnecting')
      source.addEventListener('hello', () => {
        setSseState('live')
        setApiReachable(true)
      })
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

  const connectionLabel = offline
    ? 'Offline'
    : sseState === 'live'
      ? 'Live'
      : sseState === 'connecting'
        ? 'Verbinde …'
        : 'Polling'
  const connectionTitle = offline
    ? 'Keine Verbindung zum Server'
    : lastEventAt
      ? `Letztes Ereignis ${timeAgo(lastEventAt)}`
      : 'Echtzeit-Verbindung'

  return (
    <div className="app">
      <a
        className="skip-link"
        href="#main"
        onClick={(event) => {
          event.preventDefault()
          document.getElementById('main')?.focus()
        }}
      >
        Zum Inhalt springen
      </a>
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
            <span
              className={`connection-pill sse-${offline ? 'offline' : sseState}`}
              title={connectionTitle}
              role="status"
              aria-live="polite"
            >
              <span className="connection-dot" aria-hidden="true" />
              {connectionLabel}
            </span>
          </div>
        </div>
        {offline && (
          <div className="offline-banner" role="status" aria-live="polite">
            <WifiOff size={16} aria-hidden="true" />
            <span>
              <strong>Offline:</strong> Keine Verbindung zum Server. Live-Daten brauchen eine
              Verbindung
              {overview ? ' – angezeigte Daten können veraltet sein.' : '.'}
            </span>
            <button type="button" className="offline-retry" onClick={reloadAll}>
              <RefreshCw size={14} aria-hidden="true" /> Erneut versuchen
            </button>
          </div>
        )}
      </header>

      <main className="main" id="main" tabIndex={-1}>
        {globalError && (
          <div className="global-error page-shell" role="alert">
            <span>{globalError}</span>
            <button type="button" className="btn btn-small btn-ghost" onClick={reloadAll}>
              <RefreshCw size={14} aria-hidden="true" /> Erneut laden
            </button>
          </div>
        )}

        {route === 'lagebild' && (
          <Overview
            overview={overview}
            loading={overviewLoading}
            error={globalError}
            offline={offline}
            onRetry={reloadAll}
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
            offline={offline}
            onOpenItem={openItem}
          />
        )}
        {route === 'katalog' && (
          <CatalogPage
            catalog={catalog}
            loading={catalogLoading}
            error={globalError}
            offline={offline}
            onRetry={reloadAll}
            onOpenSource={openSource}
            onOpenFeed={openFeed}
          />
        )}
        {route === 'quellen' && (
          <SourcesPage
            overview={overview}
            loading={overviewLoading}
            error={globalError}
            offline={offline}
            onReload={loadOverview}
            onRetry={reloadAll}
            onOpenSource={openSource}
          />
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
            <span>{label === 'Datenkatalog' ? 'Katalog' : label}</span>
          </a>
        ))}
      </nav>

      <SourceDrawer sourceId={selectedSourceId} onClose={closeSource} onOpenFeed={openFeed} />
      <ItemDrawer itemId={selectedItemId} onClose={closeItem} onOpenSource={openSource} />
    </div>
  )
}
