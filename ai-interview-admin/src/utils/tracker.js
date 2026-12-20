const SESSION_KEY = 'admin_pv_session_id'
const SESSION_TTL = 24 * 60 * 60 * 1000

function getSessionId() {
  try {
    const raw = localStorage.getItem(SESSION_KEY)
    if (raw) {
      const { id, ts } = JSON.parse(raw)
      if (typeof id === 'string' && ts <= Date.now() && Date.now() - ts < SESSION_TTL) return id
    }
  } catch (_) {}
  const id = crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2)
  try { localStorage.setItem(SESSION_KEY, JSON.stringify({ id, ts: Date.now() })) } catch (_) {}
  return id
}

export function trackPageView(path) {
  const body = JSON.stringify({ page_path: '/admin' + path, session_id: getSessionId() })
  fetch('/api/v1/track/pageview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body,
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    keepalive: true,
  }).catch(() => {})
}
