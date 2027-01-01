import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  BookOpen,
  CheckCircle2,
  Eye,
  EyeOff,
  ExternalLink,
  KeyRound,
  Save,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { api } from '../api.js'
import { formatDateTime } from '../format.js'
import { AuthBadge, KindBadge } from '../components/Badges.jsx'

export default function KeysPage({ onChanged }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [drafts, setDrafts] = useState({})
  const [visible, setVisible] = useState({})
  const [busy, setBusy] = useState({})
  const [confirming, setConfirming] = useState({})
  const [messages, setMessages] = useState({})

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const payload = await api.keys()
      setData(payload)
      setError('')
    } catch (err) {
      setError(err.message || 'API-Keys konnten nicht geladen werden.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const keys = data?.keys || []
  const counts = data?.counts || { total: keys.length, configured: 0 }
  const sortedKeys = useMemo(
    () => [...keys].sort((a, b) => Number(b.configured) - Number(a.configured)),
    [keys],
  )

  const updateMessage = (sourceId, message) =>
    setMessages((current) => ({ ...current, [sourceId]: message }))

  const save = async (event, entry) => {
    event.preventDefault()
    const value = (drafts[entry.id] || '').trim()
    if (!value) {
      updateMessage(entry.id, { type: 'error', text: 'Bitte einen API-Key eingeben.' })
      return
    }
    if (value.length < 4) {
      updateMessage(entry.id, { type: 'error', text: 'Der API-Key muss mindestens 4 Zeichen lang sein.' })
      return
    }
    setBusy((current) => ({ ...current, [entry.id]: true }))
    updateMessage(entry.id, null)
    try {
      const result = await api.setKey(entry.id, value)
      setDrafts((current) => ({ ...current, [entry.id]: '' }))
      setVisible((current) => ({ ...current, [entry.id]: false }))
      updateMessage(entry.id, { type: 'ok', text: `API-Key gespeichert (${result.masked}).` })
      await load()
      await onChanged?.()
    } catch (err) {
      updateMessage(entry.id, {
        type: 'error',
        text: err.message || 'API-Key konnte nicht gespeichert werden.',
      })
    } finally {
      setBusy((current) => ({ ...current, [entry.id]: false }))
    }
  }

  const remove = async (entry) => {
    setBusy((current) => ({ ...current, [entry.id]: true }))
    updateMessage(entry.id, null)
    try {
      await api.deleteKey(entry.id)
      setConfirming((current) => ({ ...current, [entry.id]: false }))
      updateMessage(entry.id, { type: 'ok', text: 'API-Key entfernt.' })
      await load()
      await onChanged?.()
    } catch (err) {
      setConfirming((current) => ({ ...current, [entry.id]: false }))
      updateMessage(entry.id, {
        type: 'error',
        text: err.message || 'API-Key konnte nicht entfernt werden.',
      })
    } finally {
      setBusy((current) => ({ ...current, [entry.id]: false }))
    }
  }

  return (
    <div className="page-shell">
      <div className="section-head">
        <div>
          <span className="eyebrow">Zugänge · API-Keys</span>
          <h2>API-Keys verwalten</h2>
          <p className="section-sub">
            Hinterlege API-Keys für Quellen mit Key-Pflicht. Die Keys bleiben im Backend und werden
            in der Oberfläche nur maskiert angezeigt.
          </p>
        </div>
        <div className="section-note">
          <KeyRound size={14} aria-hidden="true" /> {counts.configured} von {counts.total} hinterlegt
        </div>
      </div>

      <div className="key-security">
        <ShieldCheck size={18} aria-hidden="true" />
        <div>
          <strong>Sicher hinterlegt</strong>
          <p>
            Keys werden ausschließlich serverseitig in der geschützten SQLite-Datenbank gespeichert
            (Dateirechte 0600), nie vollständig an die Oberfläche zurückgegeben und nicht geloggt.
            Die Oberfläche hat kein Login – nur im vertrauenswürdigen LAN betreiben.
          </p>
        </div>
      </div>

      {loading && keys.length === 0 && <div className="loading-block">API-Keys werden geladen …</div>}
      {error && (
        <div className="error-box" role="alert">
          {error}{' '}
          <button type="button" className="text-button" onClick={load}>Erneut laden</button>
        </div>
      )}

      {!loading && !error && keys.length === 0 && (
        <div className="empty-state">
          <strong>Keine Key-Quellen im Katalog.</strong>
        </div>
      )}

      <section className="key-list">
        {sortedKeys.map((entry) => {
          const isBusy = Boolean(busy[entry.id])
          const message = messages[entry.id]
          const isVisible = Boolean(visible[entry.id])
          const isConfirming = Boolean(confirming[entry.id])
          const draft = drafts[entry.id] || ''
          return (
            <article className="key-card" key={entry.id}>
              <header className="key-card-head">
                <span className="icon-tile tone-amber" aria-hidden="true">
                  <KeyRound size={19} />
                </span>
                <div className="key-card-title">
                  <h3>{entry.name}</h3>
                  <span>{entry.publisher || 'Herausgeber unbekannt'}</span>
                </div>
                <span className={`badge key-state ${entry.configured ? 'configured' : 'missing'}`}>
                  {entry.configured ? (
                    <CheckCircle2 size={13} aria-hidden="true" />
                  ) : (
                    <KeyRound size={13} aria-hidden="true" />
                  )}
                  {entry.configured ? 'Hinterlegt' : 'Nicht hinterlegt'}
                </span>
              </header>

              <p className="key-description">{entry.description}</p>

              <div className="key-meta">
                <KindBadge kind={entry.kind} />
                <AuthBadge auth={entry.auth} />
                {entry.configured && (
                  <span className="key-current">
                    Key <code>{entry.masked}</code> · gespeichert {formatDateTime(entry.updated_at)}
                  </span>
                )}
              </div>

              <form className="key-form" onSubmit={(event) => save(event, entry)}>
                <label className="filter-field key-field">
                  <span>{entry.key_label}</span>
                  <div className="key-input-row">
                    <input
                      type={isVisible ? 'text' : 'password'}
                      value={draft}
                      onChange={(event) =>
                        setDrafts((current) => ({ ...current, [entry.id]: event.target.value }))
                      }
                      placeholder={entry.key_placeholder}
                      autoComplete="new-password"
                      autoCapitalize="off"
                      spellCheck={false}
                      minLength={4}
                      maxLength={2048}
                      disabled={isBusy}
                    />
                    <button
                      type="button"
                      className="btn btn-small btn-ghost key-eye"
                      onClick={() =>
                        setVisible((current) => ({ ...current, [entry.id]: !current[entry.id] }))
                      }
                      aria-label={`${isVisible ? 'Eingabe verbergen' : 'Eingabe anzeigen'} für ${entry.name}`}
                      aria-pressed={isVisible}
                    >
                      {isVisible ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
                    </button>
                  </div>
                  <small className="key-limit">Mindestens 4 Zeichen; Leerzeichen am Rand werden entfernt.</small>
                </label>
                <div className="key-actions">
                  <button
                    type="submit"
                    className="btn btn-small btn-primary"
                    disabled={isBusy || !draft.trim()}
                  >
                    <Save size={14} aria-hidden="true" />
                    {isBusy ? 'Speichert …' : entry.configured ? 'Key ersetzen' : 'Key speichern'}
                  </button>
                </div>
              </form>

              {entry.configured && !isConfirming && (
                <div className="key-remove-row">
                  <button
                    type="button"
                    className="btn btn-small btn-ghost key-remove"
                    onClick={() => {
                      updateMessage(entry.id, null)
                      setConfirming((current) => ({ ...current, [entry.id]: true }))
                    }}
                    disabled={isBusy}
                  >
                    <Trash2 size={14} aria-hidden="true" /> Key entfernen
                  </button>
                </div>
              )}

              {isConfirming && (
                <div className="key-confirm" role="group" aria-label={`API-Key für ${entry.name} entfernen`}>
                  <span>
                    Key für „{entry.name}“ endgültig entfernen? Die Quelle verliert ihren Zugang.
                  </span>
                  <div className="key-actions">
                    <button
                      type="button"
                      className="btn btn-small btn-danger"
                      onClick={() => remove(entry)}
                      disabled={isBusy}
                    >
                      <Trash2 size={14} aria-hidden="true" />
                      {isBusy ? 'Entfernt …' : 'Endgültig entfernen'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-small btn-ghost"
                      onClick={() => setConfirming((current) => ({ ...current, [entry.id]: false }))}
                      disabled={isBusy}
                      autoFocus
                    >
                      Abbrechen
                    </button>
                  </div>
                </div>
              )}

              <p className="key-help">{entry.key_help}</p>

              {message && (
                <div
                  className={`inline-message ${message.type}`}
                  role={message.type === 'error' ? 'alert' : 'status'}
                >
                  {message.text}
                </div>
              )}

              <footer className="key-card-foot">
                <div className="catalog-links">
                  {entry.docs_url && (
                    <a href={entry.docs_url} target="_blank" rel="noreferrer">
                      <BookOpen size={14} aria-hidden="true" /> Doku
                    </a>
                  )}
                  {entry.upstream_url && (
                    <a href={entry.upstream_url} target="_blank" rel="noreferrer">
                      <ExternalLink size={14} aria-hidden="true" /> Anbieter
                    </a>
                  )}
                </div>
                {entry.notes && <span className="key-note">{entry.notes}</span>}
              </footer>
            </article>
          )
        })}
      </section>

      <p className="page-footnote">
        Hinweis: Die Key-Quellen sind im Katalog als Katalog-/Key-Quellen geführt. Ein hinterlegter
        Key wird sicher gespeichert und steht für den Datenabruf bereit; ob eine Quelle live
        abgerufen wird, zeigt der Status im Datenkatalog.
      </p>
    </div>
  )
}
