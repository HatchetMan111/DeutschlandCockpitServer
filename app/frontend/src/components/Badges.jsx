import { CheckCircle2, AlertTriangle, CircleDot, Clock3 } from 'lucide-react'
import {
  authLabel,
  categoryLabel,
  kindLabel,
  severityLabel,
  statusLabel,
} from '../format.js'

export function StatusBadge({ status, label }) {
  const Icon =
    status === 'ok' || status === 'live'
      ? CheckCircle2
      : status === 'pending'
        ? Clock3
        : status === 'catalog_only'
          ? CircleDot
          : AlertTriangle
  return (
    <span className={`badge status-badge status-${status || 'pending'}`}>
      <Icon size={13} aria-hidden="true" />
      {label || statusLabel(status)}
    </span>
  )
}

export function SeverityBadge({ severity, dot = false }) {
  return (
    <span className={`badge severity-badge severity-${severity || 'info'}`}>
      {dot && <span className="severity-dot" aria-hidden="true" />}
      {severityLabel(severity)}
    </span>
  )
}

export function KindBadge({ kind }) {
  return <span className={`badge kind-badge kind-${kind}`}>{kindLabel(kind)}</span>
}

export function CategoryBadge({ category }) {
  return <span className="badge category-badge">{categoryLabel(category)}</span>
}

export function AuthBadge({ auth }) {
  return <span className={`badge auth-badge auth-${(auth || 'unknown').replace('/', '-')}`}>{authLabel(auth)}</span>
}
