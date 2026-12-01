import { useEffect, useState } from 'react'
import { api } from './api'

export const LEVEL_KEYS = {
  brand: ['tone', 'language', 'brand_rules', 'phrases_to_avoid'],
  personal: ['role', 'audience', 'tone', 'length', 'phrases_to_avoid', 'style_notes', 'alternatives', 'ask_when_missing'],
  project: ['audience', 'tone', 'length', 'phrases_to_avoid', 'style_notes'],
}

const HINTS = {
  role: 'e.g. Marketing manager at a B2B company',
  audience: 'Who you usually write for',
  tone: 'e.g. calm and precise',
  phrases_to_avoid: 'Add a word or phrase',
  style_notes: 'e.g. No emojis',
  brand_rules: 'Add a rule everyone must follow',
}

/* One editor for every level. Saves each field as soon as it changes. */
export function SettingsEditor({ level, scopeId, rows, defs, readOnly, onSaved, keys }) {
  const byKey = Object.fromEntries((rows || []).map((r) => [r.key, r]))
  const save = async (key, value) => {
    await api.put('/settings', { level, scope_id: scopeId, key, value })
    onSaved && onSaved()
  }
  return (
    <div className="settings-grid">
      {(keys || LEVEL_KEYS[level]).map((key) => (
        <Field key={key} k={key} def={defs[key]} row={byKey[key]} readOnly={readOnly} onSave={(v) => save(key, v)} />
      ))}
    </div>
  )
}

function Field({ k, def, row, readOnly, onSave }) {
  const value = row?.value
  const [draft, setDraft] = useState(value ?? '')
  const [item, setItem] = useState('')
  useEffect(() => setDraft(value ?? ''), [value])
  const origin = row?.origin === 'chat' ? <span className="origin">saved from chat</span> : null

  let control
  if (def.type === 'list') {
    const list = value || []
    control = (
      <div>
        <div className="chips">
          {list.length === 0 && <span className="muted">Nothing yet</span>}
          {list.map((v) => (
            <span className="chip" key={v}>
              {v}
              {!readOnly && <button className="chip-x" title="Remove" onClick={() => onSave(list.filter((x) => x !== v))}>×</button>}
            </span>
          ))}
        </div>
        {!readOnly && (
          <form className="inline-add" onSubmit={(e) => { e.preventDefault(); if (item.trim()) { onSave([...list, item.trim()]); setItem('') } }}>
            <input value={item} placeholder={HINTS[k] || 'Add'} onChange={(e) => setItem(e.target.value)} />
            <button className="btn small">Add</button>
          </form>
        )}
      </div>
    )
  } else if (def.type === 'bool') {
    control = (
      <label className="toggle">
        <input type="checkbox" disabled={readOnly} checked={!!value} onChange={(e) => onSave(e.target.checked)} />
        <span>{value ? 'On' : 'Off'}</span>
      </label>
    )
  } else if (def.type === 'choice') {
    control = (
      <select disabled={readOnly} value={value || ''} onChange={(e) => onSave(e.target.value)}>
        <option value="">Not set</option>
        {def.choices.map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    )
  } else {
    control = readOnly ? <div>{value || <span className="muted">Not set</span>}</div> : (
      <input value={draft} placeholder={HINTS[k] || 'Not set'} onChange={(e) => setDraft(e.target.value)}
        onBlur={() => draft !== (value ?? '') && onSave(draft)}
        onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
    )
  }
  return (
    <div className="field">
      <div className="field-label">{def.label} {origin}</div>
      {control}
    </div>
  )
}

/* ---------------------------------------------------------- Knowledge */

export function KnowledgePage({ me, brand, onChanged }) {
  const [tab, setTab] = useState(me.tabs[0])
  const [data, setData] = useState({ items: [], brand_settings: [] })
  const [editing, setEditing] = useState(null)
  const load = () => api.get(`/knowledge?brand_id=${brand.id}`).then(setData)
  useEffect(() => { load() }, [brand.id])

  const items = data.items.filter((i) => i.tab === tab)
  const saveItem = async () => {
    if (editing.id) await api.put(`/knowledge/${editing.id}`, { ...editing, brand_id: brand.id, tab })
    else await api.post('/knowledge', { ...editing, brand_id: brand.id, tab })
    setEditing(null); load()
  }
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Knowledge</h1>
          <p className="muted">Details are shared across your organisation. The assistant uses them in every answer for {brand.name}.</p>
        </div>
        {me.user.role === 'admin' ? <button className="btn" onClick={() => setEditing({ title: '', body: '' })}>+ Add detail</button>
          : <span className="badge">View only: an admin manages this</span>}
      </div>
      <div className="tabs">
        {me.tabs.map((t) => (
          <button key={t} className={'tab' + (t === tab ? ' active' : '')} onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>

      {tab === 'Brand' && (
        <div className="card brand-card">
          <div className="card-head">
            <h3>Brand settings</h3>
            <span className="badge lock">🔒 Brand level: applies to everyone, cannot be overridden below</span>
          </div>
          <SettingsEditor level="brand" scopeId={brand.id} rows={data.brand_settings} defs={me.setting_defs}
            readOnly={me.user.role !== 'admin'} onSaved={() => { load(); onChanged() }} />
        </div>
      )}

      {editing && (
        <div className="card">
          <input className="title-input" placeholder="Title" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} />
          <textarea rows={4} placeholder="Details" value={editing.body} onChange={(e) => setEditing({ ...editing, body: e.target.value })} />
          <div className="row-end">
            <button className="btn ghost" onClick={() => setEditing(null)}>Cancel</button>
            <button className="btn" onClick={saveItem} disabled={!editing.title.trim()}>Save</button>
          </div>
        </div>
      )}
      {items.map((i) => (
        <div className="card" key={i.id}>
          <div className="card-head">
            <h3>{i.title}</h3>
            {me.user.role === 'admin' && <div>
              <button className="link" onClick={() => setEditing(i)}>Edit</button>
              <button className="link danger" onClick={async () => { await api.del(`/knowledge/${i.id}`); load() }}>Delete</button>
            </div>}
          </div>
          <p>{i.body}</p>
        </div>
      ))}
      {items.length === 0 && !editing && <p className="muted">No details in this tab yet.</p>}
    </div>
  )
}

/* ---------------------------------------------------------- Projects */

export function ProjectsPage({ me, brand, projects, reloadProjects, activeProject, setActiveProject, onChanged }) {
  const [settings, setSettings] = useState({})
  const [wizard, setWizard] = useState(false)
  const load = () => api.get(`/memory?brand_id=${brand.id}`).then((m) =>
    setSettings(Object.fromEntries(m.projects.map((p) => [p.id, p.settings]))))
  useEffect(() => { load() }, [brand.id, projects.length])

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Projects</h1>
          <p className="muted">Saved profiles for a campaign or piece of work. Project settings override your personal defaults, never the brand rules. Only you see them.</p>
        </div>
        <button className="btn" onClick={() => setWizard(true)}>+ New project</button>
      </div>
      {wizard && <SetupWizard me={me} brand={brand} onClose={() => setWizard(false)}
        onCreated={(id) => { setWizard(false); reloadProjects(); setActiveProject(id); onChanged() }} />}
      {projects.map((p) => (
        <div className={'card' + (p.id === activeProject ? ' selected' : '')} key={p.id}>
          <div className="card-head">
            <div>
              <h3>{p.name}</h3>
              <p className="muted">{p.goal}</p>
            </div>
            <div className="row-end">
              {p.id === activeProject ? <span className="badge">Active in chat</span> :
                <button className="btn small ghost" onClick={() => setActiveProject(p.id)}>Use in chat</button>}
              <button className="link danger" onClick={async () => { await api.del(`/projects/${p.id}`); reloadProjects(); onChanged() }}>Delete</button>
            </div>
          </div>
          <SettingsEditor level="project" scopeId={p.id} rows={settings[p.id]} defs={me.setting_defs} onSaved={() => { load(); onChanged() }} />
        </div>
      ))}
    </div>
  )
}

export function PreferencesPage({ me, onChanged, onErased }) {
  const [rows, setRows] = useState([])
  const load = () => api.get(`/memory?brand_id=${me.brands[0].id}`).then((m) => setRows(m.personal))
  useEffect(() => { load() }, [])
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>My preferences</h1>
          <p className="muted">Your defaults across all brands and projects. A project can override them. Only you see them.</p>
        </div>
      </div>
      <div className="card">
        <SettingsEditor level="personal" scopeId={me.user.id} rows={rows} defs={me.setting_defs} onSaved={() => { load(); onChanged() }} />
      </div>
      <div className="card danger-zone">
        <h3>Delete my data</h3>
        <p className="muted">Removes your personal settings, projects, chats and change history for good. Brand knowledge stays, because it belongs to the organisation.</p>
        <button className="btn danger" onClick={async () => {
          if (!window.confirm('Delete all your data? This cannot be undone.')) return
          await api.del('/me/data'); load(); onErased()
        }}>Delete everything about me</button>
      </div>
    </div>
  )
}

/* ---------------------------------------------------------- Guided setup (F7) */

const SAMPLES = {
  'Event promotion': { audience: '', tone: 'clear and inviting', length: 'short', style_notes: ['One call to action per post'] },
  'Thought leadership': { audience: '', tone: 'confident and practical', length: 'medium', style_notes: ['Lead with one concrete number or example'] },
  'Results reporting': { audience: 'Leadership team', tone: 'neutral and precise', length: 'long', style_notes: ['Weaknesses first'] },
}

function SetupWizard({ me, brand, onClose, onCreated }) {
  const [mode, setMode] = useState(null)
  const [step, setStep] = useState(0)
  const [p, setP] = useState({ name: '', goal: '', settings: {} })
  const [examples, setExamples] = useState(['', ''])
  const [busy, setBusy] = useState(false)
  const set = (k, v) => setP({ ...p, settings: { ...p.settings, [k]: v } })

  const questions = [
    { label: 'What is the project called?', el: <input autoFocus value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} placeholder="e.g. Autumn newsletter" /> },
    { label: 'What should it achieve?', el: <input value={p.goal} onChange={(e) => setP({ ...p, goal: e.target.value })} placeholder="e.g. 200 demo bookings" /> },
    { label: 'Who is it for?', el: <input value={p.settings.audience || ''} onChange={(e) => set('audience', e.target.value)} placeholder="e.g. HR managers in Finnish SMEs" /> },
    { label: 'How should it sound?', el: <input value={p.settings.tone || ''} onChange={(e) => set('tone', e.target.value)} placeholder={`Leave empty to use the brand tone`} /> },
    { label: 'Anything to avoid? (comma separated)', el: <input value={(p.settings.phrases_to_avoid || []).join(', ')} onChange={(e) => set('phrases_to_avoid', e.target.value.split(',').map((s) => s.trim()).filter(Boolean))} placeholder="e.g. synergy, cutting-edge" /> },
  ]

  const fromExamples = async () => {
    setBusy(true)
    try {
      const s = await api.post('/setup/from-examples', { examples })
      setP({ ...p, settings: { ...p.settings, ...s } }); setMode('review')
    } finally { setBusy(false) }
  }

  const create = async () => {
    const r = await api.post('/projects', { ...p, brand_id: brand.id })
    onCreated(r.id)
  }

  return (
    <div className="card wizard">
      <div className="card-head"><h3>New project for {brand.name}</h3><button className="link" onClick={onClose}>Close</button></div>
      {!mode && (
        <div className="choice-grid">
          <button className="choice" onClick={() => setMode('questions')}><b>Answer a few questions</b><span>Five short questions, about a minute.</span></button>
          <button className="choice" onClick={() => setMode('examples')}><b>Paste example texts</b><span>The assistant suggests settings from texts you like. The texts are not stored.</span></button>
          <button className="choice" onClick={() => setMode('sample')}><b>Start from a sample profile</b><span>Pick a ready profile and adjust it.</span></button>
        </div>
      )}
      {mode === 'questions' && (
        <div>
          <p className="muted">Question {step + 1} of {questions.length}</p>
          <label className="q">{questions[step].label}{questions[step].el}</label>
          <div className="row-end">
            {step > 0 && <button className="btn ghost" onClick={() => setStep(step - 1)}>Back</button>}
            {step < questions.length - 1 ? <button className="btn" disabled={step === 0 && !p.name.trim()} onClick={() => setStep(step + 1)}>Next</button>
              : <button className="btn" onClick={() => setMode('review')}>Review</button>}
          </div>
        </div>
      )}
      {mode === 'examples' && (
        <div>
          <label className="q">Project name<input value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} /></label>
          {examples.map((x, i) => (
            <textarea key={i} rows={3} placeholder={`Example text ${i + 1}`} value={x} onChange={(e) => setExamples(examples.map((y, j) => (j === i ? e.target.value : y)))} />
          ))}
          <div className="row-end">
            <button className="btn ghost" onClick={() => setExamples([...examples, ''])}>+ Another example</button>
            <button className="btn" disabled={busy || !p.name.trim()} onClick={fromExamples}>{busy ? 'Reading…' : 'Suggest settings'}</button>
          </div>
        </div>
      )}
      {mode === 'sample' && (
        <div>
          <label className="q">Project name<input value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} /></label>
          <div className="choice-grid">
            {Object.entries(SAMPLES).map(([name, s]) => (
              <button key={name} className="choice" disabled={!p.name.trim()} onClick={() => { setP({ ...p, settings: { ...s } }); setMode('review') }}>
                <b>{name}</b><span>{s.tone}, {s.length}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      {mode === 'review' && (
        <div>
          <p>Check these before saving. Nothing is stored until you click Save.</p>
          <label className="q">Project name<input value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} /></label>
          <label className="q">Goal<input value={p.goal} onChange={(e) => setP({ ...p, goal: e.target.value })} /></label>
          <div className="settings-grid">
            {['audience', 'tone'].map((k) => (
              <label className="field" key={k}><div className="field-label">{me.setting_defs[k].label}</div>
                <input value={p.settings[k] || ''} onChange={(e) => set(k, e.target.value)} /></label>
            ))}
            <label className="field"><div className="field-label">Length</div>
              <select value={p.settings.length || ''} onChange={(e) => set('length', e.target.value)}>
                <option value="">Not set</option>{['short', 'medium', 'long'].map((c) => <option key={c}>{c}</option>)}
              </select></label>
            {['phrases_to_avoid', 'style_notes'].map((k) => (
              <label className="field" key={k}><div className="field-label">{me.setting_defs[k].label} (comma separated)</div>
                <input value={(p.settings[k] || []).join(', ')} onChange={(e) => set(k, e.target.value.split(',').map((s) => s.trim()).filter(Boolean))} /></label>
            ))}
          </div>
          <div className="row-end">
            <button className="btn ghost" onClick={() => setMode(null)}>Start over</button>
            <button className="btn" disabled={!p.name.trim()} onClick={create}>Save project</button>
          </div>
        </div>
      )}
    </div>
  )
}
