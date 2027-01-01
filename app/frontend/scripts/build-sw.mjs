#!/usr/bin/env node
// Erzeugt dist/sw.js nach dem Vite-Build mit einer versionierten Precache-Liste
// aller Shell-Dateien (HTML, Manifest, Icons, gehashte JS/CSS-Bundles).
import { createHash } from 'node:crypto'
import { readdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const scriptDir = dirname(fileURLToPath(import.meta.url))
const distDir = join(scriptDir, '..', 'dist')

async function walk(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  const files = []
  for (const entry of entries) {
    const full = join(dir, entry.name)
    if (entry.isDirectory()) files.push(...(await walk(full)))
    else if (entry.isFile()) files.push(full)
  }
  return files
}

const files = (await walk(distDir))
  .filter((file) => relative(distDir, file) !== 'sw.js')
  .sort()

if (!files.some((file) => relative(distDir, file) === 'index.html')) {
  throw new Error('dist/index.html fehlt – bitte zuerst vite build ausführen.')
}

const hash = createHash('sha256')
const urls = new Set(['/'])
const fileContents = new Map()
for (const file of files) {
  const rel = relative(distDir, file).split(sep).join('/')
  const content = await readFile(file)
  fileContents.set(rel, content)
  hash.update(rel)
  hash.update(content)
  urls.add(`/${rel}`)
}
// index.html liegt als "/" UND "/index.html" im Cache (Navigation offline).
const version = hash.digest('hex').slice(0, 12)
const precache = [...urls].sort((a, b) => {
  if (a === '/') return -1
  if (b === '/') return 1
  return a.localeCompare(b)
})

const sw = `// Automatisch erzeugt von scripts/build-sw.mjs – nicht manuell bearbeiten.
const CACHE_NAME = 'dc-shell-${version}'
const PRECACHE_URLS = ${JSON.stringify(precache, null, 2)}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) =>
        cache.addAll(PRECACHE_URLS.map((url) => new Request(url, { cache: 'reload' }))),
      )
      .then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith('dc-shell-') && key !== CACHE_NAME)
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return
  // Live-API und Healthcheck nie cachen – auch keine Offline-Fake-Daten.
  if (url.pathname === '/api' || url.pathname.startsWith('/api/') || url.pathname === '/health') return

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok) return response
          return caches.match('/index.html').then((cached) => cached || response)
        })
        .catch(() =>
          caches
            .match('/index.html')
            .then((cached) => cached || caches.match('/'))
            .then((cached) => cached || Response.error()),
        ),
    )
    return
  }

  if (url.pathname === '/sw.js' || url.pathname === '/manifest.webmanifest') {
    event.respondWith(fetch(request).catch(() => caches.match(request)))
    return
  }

  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached
      return fetch(request).then((response) => {
        if (response && response.ok && response.type === 'basic' && url.pathname.startsWith('/assets/')) {
          const copy = response.clone()
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy))
        }
        return response
      })
    }),
  )
})
`

await writeFile(join(distDir, 'sw.js'), sw, 'utf8')
console.log(`sw.js geschrieben (${precache.length} Einträge, Version ${version})`)
