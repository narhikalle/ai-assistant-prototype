function readStored() {
  try { return Number(localStorage.getItem('demoUser')) || null } catch { return null }
}
let userId = readStored()

export function setUser(id) {
  userId = id
  try {
    if (id) localStorage.setItem('demoUser', String(id))
    else localStorage.removeItem('demoUser')
  } catch { /* private mode: keeps working for this page load */ }
}
export const getUser = () => userId

async function call(method, path, body) {
  const res = await fetch('/api' + path, {
    method,
    headers: { 'Content-Type': 'application/json', ...(userId ? { 'X-User-Id': String(userId) } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail || msg } catch { /* ignore */ }
    throw new Error(msg)
  }
  return res.json()
}

export const api = {
  get: (p) => call('GET', p),
  post: (p, b) => call('POST', p, b || {}),
  put: (p, b) => call('PUT', p, b),
  del: (p) => call('DELETE', p),
}

export const LEVEL_LABEL = { brand: 'Brand', personal: 'Me', preset: 'Task type', project: 'Project', task: 'This chat' }

export function fmt(value) {
  if (Array.isArray(value)) return value.join(', ')
  if (value === true) return 'On'
  if (value === false) return 'Off'
  return String(value ?? '')
}
