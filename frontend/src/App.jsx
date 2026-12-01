import { useEffect, useState } from 'react'
import { api, getUser, setUser } from './api'
import { ChatPanel } from './Chat'
import { KnowledgePage, PreferencesPage, ProjectsPage } from './Settings'
import { Onboarding } from './Onboarding'

function takeFlag() {
  try { const f = sessionStorage.getItem('afterOnboard'); sessionStorage.removeItem('afterOnboard'); return f } catch { return null }
}
const AFTER_ONBOARD = takeFlag()

const NAV = [
  { id: 'knowledge', icon: '📚', label: 'Knowledge' },
  { id: 'projects', icon: '📁', label: 'Projects' },
  { id: 'preferences', icon: '👤', label: 'My preferences' },
]

export default function App() {
  const [me, setMe] = useState(null)
  const [users, setUsers] = useState([])
  const [brandId, setBrandId] = useState(null)
  const [page, setPage] = useState('knowledge')
  const [projects, setProjects] = useState([])
  const [activeProject, setActiveProject] = useState(null)
  const [version, setVersion] = useState(0) // bump to refresh settings views
  const [toasts, setToasts] = useState([])
  const [error, setError] = useState(null)
  const [needsOnboarding, setNeedsOnboarding] = useState(!getUser())

  const bump = () => setVersion((v) => v + 1)
  const toast = (t) => {
    const id = Math.random()
    setToasts((ts) => [...ts, { ...t, id }])
    setTimeout(() => setToasts((ts) => ts.filter((x) => x.id !== id)), t.undo ? 10000 : 4000)
  }

  const loadMe = () => api.get('/me').then((m) => {
    setMe(m); setBrandId(m.brands[0]?.id); setError(null)
  }).catch((e) => {
    if (e.message === 'Unknown user') { setUser(null); setNeedsOnboarding(true) } else setError(e.message)
  })
  useEffect(() => { if (!needsOnboarding) { loadMe(); api.get('/demo-users').then(setUsers) } }, [needsOnboarding])

  const startOver = async () => {
    if (!window.confirm('Start over? This deletes everything you saved in this demo.')) return
    if (me?.user.role === 'visitor') { try { await api.del('/visitor') } catch { /* already gone */ } }
    setUser(null); window.location.reload()
  }

  const reloadProjects = () => brandId && api.get(`/projects?brand_id=${brandId}`).then((ps) => {
    setProjects(ps)
    setActiveProject((cur) => (ps.some((p) => p.id === cur) ? cur : ps[0]?.id ?? null))
  })
  useEffect(() => { reloadProjects() }, [brandId, me?.user.id])

  if (needsOnboarding) {
    return <Onboarding onDone={(mode) => {
      try { sessionStorage.setItem('afterOnboard', mode) } catch { /* ignore */ }
      window.location.reload()
    }} />
  }
  if (error) return <div className="boot">Cannot reach the backend: {error}. Is it running on port 8000?</div>
  if (!me || !brandId) return <div className="boot">Loading…</div>
  const brand = me.brands.find((b) => b.id === brandId)

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo"><span className="logo-mark">✦</span> Assistant <span className="proto-badge">Student prototype</span></div>
        <div className="top-right">
          <label className="brand-switch">Brand
            <select value={brandId} onChange={(e) => setBrandId(Number(e.target.value))}>
              {me.brands.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <span className={'model-badge ' + me.provider_name} title="Which model answers">{me.provider}</span>
          <button className="btn reset" onClick={startOver} title="Delete your demo data and go back to the start screen">↺ Start over</button>
          <label className="user-switch" title="Switch demo user to show tenant isolation">
            <select value={getUser()} onChange={(e) => { setUser(Number(e.target.value)); window.location.reload() }}>
              {me.user.role === 'visitor' && <option value={me.user.id}>{me.user.name} (you) · {me.org.name}</option>}
              {users.map((u) => <option key={u.id} value={u.id}>{u.name} · {u.org}</option>)}
            </select>
          </label>
        </div>
      </header>
      <div className="body">
        <nav className="sidenav">
          <div className="org">{me.org.name}</div>
          {NAV.map((n) => (
            <button key={n.id} className={'nav-item' + (page === n.id ? ' active' : '')} onClick={() => setPage(n.id)}>
              <span>{n.icon}</span>{n.label}
            </button>
          ))}
          <div className="nav-foot muted small">LUT Holistic Digital Service Development · Project B. Made-up demo data.</div>
        </nav>
        <main className="main">
          {page === 'knowledge' && <KnowledgePage key={brandId} me={me} brand={brand} onChanged={bump} />}
          {page === 'projects' && <ProjectsPage key={'p' + version} me={me} brand={brand} projects={projects} reloadProjects={reloadProjects}
            activeProject={activeProject} setActiveProject={setActiveProject} onChanged={bump} />}
          {page === 'preferences' && <PreferencesPage key={version} me={me} onChanged={bump}
            onErased={() => { reloadProjects(); bump(); toast({ text: 'All your data was deleted.' }) }} />}
        </main>
        <ChatPanel openMemoryFirst={AFTER_ONBOARD === 'setup'} me={me} brand={brand} projects={projects} activeProject={activeProject} setActiveProject={setActiveProject}
          version={version} bump={bump} toast={toast} openPage={setPage} />
      </div>
      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className="toast">
            <span>{t.text}</span>
            {t.undo && <button className="link light" onClick={() => { t.undo(); setToasts((ts) => ts.filter((x) => x.id !== t.id)) }}>Undo</button>}
          </div>
        ))}
      </div>
    </div>
  )
}
