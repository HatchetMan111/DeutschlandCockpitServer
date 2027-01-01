import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import './styles.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)

// Service Worker nur im Produktions-Build und nur im Secure Context (HTTPS/localhost).
// Im LAN-HTTP-Modus ist PWA-Installation/Offline-Cache nicht verfügbar; die UI bleibt nutzbar.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).catch((error) => {
      console.warn('Service Worker konnte nicht registriert werden:', error)
    })
  })
}
