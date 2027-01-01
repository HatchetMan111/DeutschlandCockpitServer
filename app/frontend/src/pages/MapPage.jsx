import { useEffect, useMemo, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { AlertTriangle, ChevronRight, Layers, MapPin, RefreshCw } from 'lucide-react'
import { api } from '../api.js'
import { formatDateTime, severityLabel, shortText, timeAgo } from '../format.js'
import { SeverityBadge } from '../components/Badges.jsx'

const SOURCE_LABELS = {
  autobahn: 'Autobahn',
  pegel: 'PegelOnline',
  strahlenschutz: 'BfS ODL',
}

function layerForItem(item) {
  if (item.source_id === 'autobahn') {
    return item.kind === 'roadworks' ? 'baustellen' : 'verkehr'
  }
  if (item.source_id === 'pegel') return 'pegel'
  if (item.source_id === 'strahlenschutz') return 'umwelt'
  return null
}

function markerStyle(item) {
  if (item.source_id === 'autobahn') {
    if (item.kind === 'roadworks') return { color: '#64748b', fillColor: '#94a3b8', radius: 3.5 }
    if (item.severity === 'severe' || item.severity === 'extreme') {
      return { color: '#7f1d1d', fillColor: '#b91c1c', radius: 6.5 }
    }
    if (item.severity === 'moderate') return { color: '#92400e', fillColor: '#d97706', radius: 5.5 }
    return { color: '#92400e', fillColor: '#f59e0b', radius: 4.5 }
  }
  if (item.source_id === 'pegel') {
    if (item.severity === 'moderate') return { color: '#92400e', fillColor: '#d97706', radius: 7 }
    return { color: '#1e3a8a', fillColor: '#2563eb', radius: 4.5 }
  }
  return { color: '#14532d', fillColor: '#16a34a', radius: 3.5 }
}

function buildPopup(item, onOpenItem) {
  const wrap = document.createElement('div')
  wrap.className = 'map-popup'

  const source = document.createElement('span')
  source.className = `map-popup-source source-${item.source_id}`
  source.textContent = `${SOURCE_LABELS[item.source_id] || item.source_id} · ${severityLabel(item.severity)}`
  wrap.appendChild(source)

  const title = document.createElement('strong')
  title.textContent = item.title
  wrap.appendChild(title)

  const meta = document.createElement('span')
  meta.className = 'map-popup-meta'
  meta.textContent = `${item.region || 'Deutschland'}${item.starts_at ? ` · ${timeAgo(item.starts_at)}` : ''}`
  wrap.appendChild(meta)

  if (item.summary) {
    const text = document.createElement('p')
    text.textContent = shortText(item.summary, 150)
    wrap.appendChild(text)
  }

  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'map-popup-button'
  button.textContent = 'Details öffnen'
  button.addEventListener('click', () => onOpenItem(item.id))
  wrap.appendChild(button)

  return wrap
}

export default function MapPage({ dataVersion, onOpenItem }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reloadToken, setReloadToken] = useState(0)
  const [tileWarning, setTileWarning] = useState(false)
  const [layers, setLayers] = useState({
    verkehr: true,
    baustellen: false,
    pegel: true,
    umwelt: false,
  })

  const mapElRef = useRef(null)
  const mapRef = useRef(null)
  const groupRef = useRef(null)
  const onOpenItemRef = useRef(onOpenItem)
  onOpenItemRef.current = onOpenItem

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .map({ limit: 8000 })
      .then((payload) => {
        if (!cancelled) setItems(payload.items || [])
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Kartendaten konnten nicht geladen werden.')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [dataVersion, reloadToken])

  useEffect(() => {
    if (!mapElRef.current || mapRef.current) return undefined
    const map = L.map(mapElRef.current, {
      center: [51.1657, 10.4515],
      zoom: 6,
      minZoom: 5,
      maxZoom: 13,
      preferCanvas: true,
      zoomControl: true,
      attributionControl: true,
    })
    const tileLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-Mitwirkende',
    })
    let tileErrors = 0
    tileLayer.on('tileerror', () => {
      tileErrors += 1
      if (tileErrors >= 2) setTileWarning(true)
    })
    tileLayer.on('tileload', () => {
      if (tileErrors > 0) {
        tileErrors = 0
        setTileWarning(false)
      }
    })
    tileLayer.addTo(map)
    L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map)
    groupRef.current = L.layerGroup().addTo(map)
    mapRef.current = map
    // Karte nach Layout-Änderungen (Mobile/Desktop) sauber nachziehen.
    const resizeObserver = new ResizeObserver(() => map.invalidateSize())
    resizeObserver.observe(mapElRef.current)
    return () => {
      resizeObserver.disconnect()
      map.remove()
      mapRef.current = null
      groupRef.current = null
    }
  }, [])

  const visibleItems = useMemo(
    () => items.filter((item) => {
      const layer = layerForItem(item)
      return layer && layers[layer]
    }),
    [items, layers],
  )

  useEffect(() => {
    const group = groupRef.current
    if (!group) return
    group.clearLayers()
    for (const item of visibleItems) {
      if (item.lat === null || item.lon === null) continue
      const style = markerStyle(item)
      const marker = L.circleMarker([item.lat, item.lon], {
        ...style,
        weight: 1.5,
        fillOpacity: 0.82,
        opacity: 0.95,
      })
      marker.bindPopup(buildPopup(item, (id) => onOpenItemRef.current(id)), {
        maxWidth: 280,
        minWidth: 220,
      })
      marker.addTo(group)
    }
  }, [visibleItems])

  const counts = useMemo(() => {
    const result = { verkehr: 0, baustellen: 0, pegel: 0, umwelt: 0 }
    for (const item of items) {
      const layer = layerForItem(item)
      if (layer) result[layer] += 1
    }
    return result
  }, [items])

  const toggleLayer = (key) => setLayers((current) => ({ ...current, [key]: !current[key] }))
  const listItems = visibleItems.filter((item) => !item.routine).slice(0, 14)
  const visibleRoutine = visibleItems.filter((item) => item.routine).slice(0, 10)
  const fallbackItems = listItems.length ? listItems : visibleRoutine

  return (
    <div className="page-shell">
      <div className="section-head">
        <div>
          <span className="eyebrow">Geodaten</span>
          <h2>Deutschlandkarte</h2>
          <p className="section-sub">
            Verkehrswarnungen, Pegel und BfS-Messstellen mit Koordinaten. Wetter- und NINA-Meldungen
            sind regionsbasiert und erscheinen im Meldungsstrom.
          </p>
        </div>
        <div className="section-note">
          {loading && <><RefreshCw size={14} className="spin" /> Karte wird geladen</>}
          {!loading && !error && <><MapPin size={14} /> {visibleItems.length} von {items.length} Punkten sichtbar</>}
        </div>
      </div>

      <div className="layer-bar" role="group" aria-label="Kartenlayer">
        <span className="layer-title"><Layers size={15} aria-hidden="true" /> Layer</span>
        <button type="button" className={`layer-chip ${layers.verkehr ? 'active' : ''}`} onClick={() => toggleLayer('verkehr')} aria-pressed={layers.verkehr}>
          <span className="legend-dot bad" aria-hidden="true" /> Verkehr <strong>{counts.verkehr}</strong>
        </button>
        <button type="button" className={`layer-chip ${layers.baustellen ? 'active' : ''}`} onClick={() => toggleLayer('baustellen')} aria-pressed={layers.baustellen}>
          <span className="legend-dot neutral" aria-hidden="true" /> Baustellen <strong>{counts.baustellen}</strong>
        </button>
        <button type="button" className={`layer-chip ${layers.pegel ? 'active' : ''}`} onClick={() => toggleLayer('pegel')} aria-pressed={layers.pegel}>
          <span className="legend-dot blue" aria-hidden="true" /> Pegel <strong>{counts.pegel}</strong>
        </button>
        <button type="button" className={`layer-chip ${layers.umwelt ? 'active' : ''}`} onClick={() => toggleLayer('umwelt')} aria-pressed={layers.umwelt}>
          <span className="legend-dot green" aria-hidden="true" /> Strahlenschutz <strong>{counts.umwelt}</strong>
        </button>
      </div>

      {error && (
        <div className="error-box">
          {error}{' '}
          <button type="button" className="text-button" onClick={() => setReloadToken((value) => value + 1)}>
            Erneut versuchen
          </button>
        </div>
      )}

      <div className="map-shell">
        <div
          ref={mapElRef}
          className="map-canvas"
          role="region"
          aria-label="Karte von Deutschland mit Messpunkten"
        />
        {loading && items.length === 0 && (
          <div className="map-loading"><RefreshCw size={18} className="spin" /> Kartendaten werden geladen …</div>
        )}
        {tileWarning && (
          <div className="map-tile-warning" role="status">
            <AlertTriangle size={15} aria-hidden="true" />
            <span>
              Kartenhintergrund (OpenStreetMap) derzeit nicht erreichbar – Messpunkte und
              Fallback-Liste bleiben nutzbar.
            </span>
          </div>
        )}
      </div>

      <div className="map-legend">
        <span><i className="legend-dot bad" /> Verkehrswarnung / Sperrung</span>
        <span><i className="legend-dot warn" /> Pegel erhöht</span>
        <span><i className="legend-dot blue" /> Pegel normal</span>
        <span><i className="legend-dot green" /> BfS-Messstelle</span>
        <span className="map-legend-note">Tiles: OpenStreetMap-Mitwirkende</span>
      </div>

      <div className="section-head compact">
        <div>
          <span className="eyebrow">Fallback-Liste</span>
          <h3>Punkte auf der Karte (Auswahl)</h3>
          <p className="section-sub">
            {fallbackItems.length > 0
              ? `${fallbackItems.length} von ${visibleItems.length} sichtbaren Punkten – alle Punkte erscheinen auf der Karte.`
              : 'Keine Punkte mit den gewählten Layern.'}
          </p>
        </div>
      </div>
      {fallbackItems.length === 0 ? (
        <div className="empty-state">Keine Punkte mit den gewählten Layern.</div>
      ) : (
        <ul className="map-list">
          {fallbackItems.map((item) => {
            const timestamp = item.starts_at || item.updated_at
            return (
              <li key={item.id}>
                <button type="button" className="map-list-item" onClick={() => onOpenItem(item.id)}>
                  <SeverityBadge severity={item.severity} dot />
                  <span className="map-list-copy">
                    <strong>{item.title}</strong>
                    <span>
                      {item.region || 'Deutschland'}
                      {timestamp ? ` · ${timeAgo(timestamp)} · ${formatDateTime(timestamp)}` : ''}
                    </span>
                  </span>
                  <ChevronRight size={16} aria-hidden="true" />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
