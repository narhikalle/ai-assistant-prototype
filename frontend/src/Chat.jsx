import { useEffect, useRef, useState } from 'react'
import { api, fmt, LEVEL_LABEL } from './api'

const SUGGESTIONS = (project) => [
  { label: 'Write a LinkedIn post', text: `Write a LinkedIn post about our ${project ? project.name : 'newest product'}` },
  { label: 'Brainstorm content ideas', text: 'Brainstorm content ideas for the next month' },
  { label: 'Summarise campaign results', text: 'Analyse these campaign results: 412 registrations, 38% attended, LinkedIn CTR 1.9%, newsletter open rate 41%' },
]
const QUICK = ['Shorter', 'More formal', 'Simpler', 'Less salesy']

/* Minimal markdown: **bold**, "- " bullets, "---" rule, line breaks. */
function Md({ text }) {
  const lines = text.split('\n')
  const inline = (s) => s.split(/(\*\*[^*]+\*\*)/g).map((p, i) =>
    p.startsWith('**') && p.endsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : p)
  return lines.map((l, i) => {
    if (l.trim() === '---') return <hr key={i} />
    if (l.startsWith('- ')) return <div key={i} className="md-li">• {inline(l.slice(2))}</div>
    if (!l.trim()) return <div key={i} className="md-gap" />
    return <div key={i}>{inline(l)}</div>
  })
}

/* Map a selection in the rendered text back to offsets in the raw text
   (the renderer drops ** and turns "- " into "• "). */
function locate(raw, selected) {
  const map = []
  let plain = ''
  for (let i = 0; i < raw.length; i++) {
    if (raw.startsWith('**', i)) { i++; continue }
    map.push(i); plain += raw[i]
  }
  const clean = selected.replace(/•\s?/g, '').trim()
  const at = plain.indexOf(clean)
  if (at < 0 || !clean) return null
  return { start: map[at], end: map[at + clean.length - 1] + 1 }
}

export function ChatPanel({ openMemoryFirst, me, brand, projects, activeProject, setActiveProject, version, bump, toast, openPage }) {
  const [tab, setTab] = useState('chat')
  const [convId, setConvId] = useState(null)
  const [messages, setMessages] = useState([])
  const [active, setActive] = useState(null)
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [presetChoice, setPresetChoice] = useState(null) // null = automatic
  const [showSettings, setShowSettings] = useState(false)
  const [showMemory, setShowMemory] = useState(!!openMemoryFirst)
  const [history, setHistory] = useState([])
  const [templates, setTemplates] = useState([])
  const [sel, setSel] = useState(null)
  const listRef = useRef(null)

  const loadActive = () => {
    const q = convId ? `conversation_id=${convId}` : `${activeProject ? `project_id=${activeProject}` : ''}${presetChoice ? `&preset=${presetChoice}` : ''}`
    api.get(`/active?brand_id=${brand.id}&${q}`).then(setActive).catch(() => {})
  }
  useEffect(loadActive, [brand.id, activeProject, convId, version, presetChoice])
  useEffect(() => { newChat() }, [brand.id, me.user.id])
  useEffect(() => { if (tab === 'history') api.get(`/conversations?brand_id=${brand.id}`).then(setHistory) }, [tab, brand.id, version])
  useEffect(() => { api.get('/templates').then(setTemplates) }, [])
  useEffect(() => { listRef.current?.scrollTo(0, listRef.current.scrollHeight) }, [messages, busy])

  function newChat() { setConvId(null); setMessages([]); setPresetChoice(null); setSel(null) }

  async function send(text) {
    text = (text ?? input).trim()
    if (!text || busy) return
    setInput(''); setBusy(true)
    setMessages((m) => [...m, { id: 'tmp', role: 'user', content: text, meta: {} }])
    try {
      const r = await api.post('/chat', { brand_id: brand.id, project_id: activeProject, conversation_id: convId, message: text, preset: presetChoice })
      setConvId(r.conversation_id)
      setMessages((m) => [...m.filter((x) => x.id !== 'tmp'), { id: 'u' + r.message.id, role: 'user', content: text, meta: {} }, r.message])
      setActive(r.active)
    } catch (e) {
      toast({ text: 'Error: ' + e.message })
      setMessages((m) => m.filter((x) => x.id !== 'tmp'))
    } finally { setBusy(false) }
  }

  async function openConversation(id) {
    const r = await api.get(`/conversations/${id}`)
    setConvId(id); setMessages(r.messages); setActive(r.active)
    setActiveProject(r.conversation.project_id)
    setPresetChoice(r.conversation.preset_manual ? r.conversation.task_preset : null)
    setTab('chat')
  }

  async function choosePreset(p) {
    setPresetChoice(p === 'auto' ? null : p)
    if (convId) { await api.post(`/conversations/${convId}/preset`, { preset: p }); loadActive() }
  }

  async function saveProposals(msg, target) {
    const proposals = msg.meta.proposals
    const r = await api.post('/proposals/save', { conversation_id: convId, proposals, target, message_id: msg.id })
    setMessages((m) => m.map((x) => (x.id === msg.id ? { ...x, meta: { ...x.meta, saved: target } } : x)))
    bump()
    if (target === 'chat') return
    const where = target === 'project' ? `project "${active?.project}"` : 'you (all projects)'
    toast({
      text: `Saved for ${where}: ${proposals.map((p) => p.label).join(', ')}`,
      undo: async () => {
        for (const ch of r.changes) await api.post(`/changes/${ch.id}/undo`)
        setMessages((m) => m.map((x) => (x.id === msg.id ? { ...x, meta: { ...x.meta, saved: 'undone' } } : x)))
        bump(); toast({ text: 'Undone. The setting is back to what it was.' })
      },
    })
  }

  function onMouseUp(msg) {
    const s = window.getSelection()
    const text = s?.toString() || ''
    if (text.trim().length < 3) return
    const loc = locate(msg.content, text)
    if (!loc) { toast({ text: 'Select text inside one paragraph to revise it.' }); return }
    setSel({ msgId: msg.id, ...loc, text: msg.content.slice(loc.start, loc.end), instruction: '' })
  }

  async function reviseSelection() {
    const r = await api.post('/revise-span', { message_id: sel.msgId, start: sel.start, end: sel.end, instruction: sel.instruction })
    setMessages((m) => m.map((x) => (x.id === sel.msgId ? r.message : x)))
    setSel(null); window.getSelection()?.removeAllRanges()
  }

  const eff = active?.effective || {}
  const project = projects.find((p) => p.id === activeProject)

  return (
    <aside className="chat-panel">
      <div className="chat-head">
        <div className="chat-tabs">
          {['chat', 'templates', 'history'].map((t) => (
            <button key={t} className={'ctab' + (tab === t ? ' active' : '')} onClick={() => setTab(t)}>{t[0].toUpperCase() + t.slice(1)}</button>
          ))}
        </div>
        <div>
          <button className="icon-btn" title="What I know about you" onClick={() => setShowMemory(true)}>🧠 What I know</button>
          <button className="icon-btn" title="New chat" onClick={() => { newChat(); setTab('chat') }}>＋</button>
        </div>
      </div>

      {tab === 'templates' && (
        <div className="list">
          <p className="muted pad">Templates start a message. Your settings still apply.</p>
          {templates.map((t) => (
            <button key={t.id} className="list-item" onClick={() => { setInput(t.prompt); setTab('chat') }}>
              <b>{t.title}</b><span className="muted">{t.prompt}…</span>
            </button>
          ))}
        </div>
      )}

      {tab === 'history' && (
        <div className="list">
          {history.length === 0 && <p className="muted pad">No chats yet for {brand.name}.</p>}
          {history.map((h) => (
            <div key={h.id} className="list-item row">
              <button className="plain" onClick={() => openConversation(h.id)}>
                <b>{h.title}</b>
                <span className="muted">{h.project || 'No project'} · {me.presets[h.task_preset] || h.task_preset} · {new Date(h.updated_at * 1000).toLocaleString()}</span>
              </button>
              <button className="link danger" onClick={async () => { await api.del(`/conversations/${h.id}`); if (h.id === convId) newChat(); bump() }}>Delete</button>
            </div>
          ))}
        </div>
      )}

      {tab === 'chat' && (
        <>
          <div className="messages" ref={listRef}>
            {messages.length === 0 && (
              <div className="empty">
                <div className="spark">✦</div>
                <h2>How can I help?</h2>
                <p className="muted">Working on {brand.name}{project ? ` · ${project.name}` : ''}</p>
                <div className="suggestions">
                  {SUGGESTIONS(project).map((s) => <button key={s.label} className="suggestion" onClick={() => send(s.text)}>{s.label}</button>)}
                </div>
              </div>
            )}
            {messages.map((m) => m.role === 'user' ? (
              <div key={m.id} className="msg user">{m.content}</div>
            ) : (
              <div key={m.id} className="msg assistant">
                <div className="bubble" onMouseUp={() => onMouseUp(m)}><Md text={m.content} /></div>
                {m.meta?.edits?.length > 0 && <div className="edited">Edited part: “{m.meta.edits.at(-1).before.slice(0, 40)}…” → rewritten</div>}
                {sel?.msgId === m.id && (
                  <form className="revise" onSubmit={(e) => { e.preventDefault(); reviseSelection() }}>
                    <div className="muted small">Revise only: “{sel.text.slice(0, 60)}{sel.text.length > 60 ? '…' : ''}”</div>
                    <input autoFocus placeholder="e.g. more formal, shorter" value={sel.instruction} onChange={(e) => setSel({ ...sel, instruction: e.target.value })} />
                    <button className="btn small" disabled={!sel.instruction.trim()}>Rewrite part</button>
                    <button type="button" className="link" onClick={() => setSel(null)}>Cancel</button>
                  </form>
                )}
                {m.meta?.proposals?.length > 0 && !m.meta.saved && (
                  <div className="proposal">
                    <div><b>Applied to this answer:</b> {m.meta.proposals.map((p) => p.label).join(', ')}</div>
                    <div className="muted small">Keep it for next time?</div>
                    <div className="proposal-actions">
                      {active?.project && <button className="btn small" onClick={() => saveProposals(m, 'project')}>Save for “{active.project}”</button>}
                      <button className="btn small" onClick={() => saveProposals(m, 'personal')}>Save for me</button>
                      <button className="btn small ghost" onClick={() => saveProposals(m, 'chat')}>Just this chat</button>
                    </div>
                  </div>
                )}
                {m.meta?.saved && m.meta.saved !== 'chat' && m.meta.saved !== 'undone' && <div className="saved-note">✓ Saved for {m.meta.saved === 'project' ? 'this project' : 'you'}</div>}
                {m.meta?.saved === 'chat' && <div className="saved-note">Kept for this chat only</div>}
                <div className="msg-foot">
                  {m.meta?.used?.[0]?.value !== 'Chat' && <div className="quick">
                    {QUICK.map((q) => <button key={q} className="qa" onClick={() => send(q)}>{q}</button>)}
                    <button className="qa" onClick={() => navigator.clipboard?.writeText(m.content)}>Copy</button>
                  </div>}
                  {m.meta?.used && (
                    <details className="used">
                      <summary>Shaped by {m.meta.used.length} settings · tip: select text to revise only that part</summary>
                      <ul>
                        {m.meta.used.map((u, i) => <li key={i}>{u.label}: <b>{fmt(u.value)}</b> <span className="lvl">{u.level.split(',').map((l) => LEVEL_LABEL[l]).join(' + ')}</span></li>)}
                        <li>Knowledge used: {m.meta.materials.join(', ')}</li>
                      </ul>
                    </details>
                  )}
                </div>
              </div>
            ))}
            {busy && <div className="msg assistant"><div className="bubble typing">Writing…</div></div>}
          </div>

          {/* Active settings bar (F3) */}
          <div className="settings-bar">
            <span className="sb-chip brand" title="Brand (switch at the top)">🏷 {brand.name}</span>
            <select className="sb-chip" value={activeProject || ''} disabled={!!convId}
              title={convId ? 'Start a new chat to change project' : 'Project profile'}
              onChange={(e) => setActiveProject(e.target.value ? Number(e.target.value) : null)}>
              <option value="">No project</option>
              {projects.map((p) => <option key={p.id} value={p.id}>📁 {p.name}</option>)}
            </select>
            <select className="sb-chip" value={presetChoice || 'auto'} onChange={(e) => choosePreset(e.target.value)} title="Task type">
              <option value="auto">✎ {active ? (me.presets[active.preset] || 'Chat') : 'Chat'} (auto)</option>
              <option value="chat">💬 Chat</option>
              <option value="write">✎ Write</option>
              <option value="analyse">📊 Analyse</option>
            </select>
            {['audience', 'tone', 'length'].filter((k) => eff[k]).map((k) => (
              <button key={k} className={'sb-chip lv-' + eff[k].level} onClick={() => setShowSettings(!showSettings)} title={`From: ${LEVEL_LABEL[eff[k].level]} ${eff[k].source}`}>
                {eff[k].label}: {fmt(eff[k].value)}
              </button>
            ))}
            <button className="sb-chip more" onClick={() => setShowSettings(!showSettings)}>{showSettings ? 'Hide' : 'All settings'}</button>
          </div>
          {showSettings && active && (
            <div className="settings-pop">
              <div className="pop-head"><b>Settings shaping the next answer</b>
                {convId && Object.values(eff).some((e) => e.level === 'task' || e.items?.some((i) => i.level === 'task')) &&
                  <button className="link" onClick={async () => { await api.post(`/conversations/${convId}/clear-chat-settings`); loadActive() }}>Clear chat-only changes</button>}
              </div>
              <table>
                <tbody>
                  {Object.entries(eff).map(([k, e]) => (
                    <tr key={k}>
                      <td>{e.label}</td>
                      <td>{e.items ? e.items.map((i) => <span key={i.text} className={'chip lv-' + i.level} title={LEVEL_LABEL[i.level]}>{i.text}</span>) : <b>{fmt(e.value)}</b>}</td>
                      <td className="lvl">{e.items ? '' : `${LEVEL_LABEL[e.level]}${e.source && e.level !== 'personal' && e.level !== 'task' ? ': ' + e.source : ''}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="legend">
                {['brand', 'personal', 'preset', 'project', 'task'].map((l) => <span key={l} className={'chip lv-' + l}>{LEVEL_LABEL[l]}</span>)}
                <span className="muted small">More specific wins. Brand rules always apply.</span>
              </div>
              <div className="row-end">
                <button className="link" onClick={() => openPage('preferences')}>Edit my preferences</button>
                {activeProject && <button className="link" onClick={() => openPage('projects')}>Edit project</button>}
              </div>
            </div>
          )}

          <form className="composer" onSubmit={(e) => { e.preventDefault(); send() }}>
            <textarea rows={2} value={input} placeholder="Ask anything, or tell me how to change the answer (e.g. shorter, less salesy)"
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
            <button className="send" disabled={busy || !input.trim()} title="Send">➤</button>
          </form>
        </>
      )}

      {showMemory && <MemoryDrawer me={me} brand={brand} version={version} bump={bump} onClose={() => setShowMemory(false)} openPage={openPage} />}
    </aside>
  )
}

/* "What I know" (F4): everything stored that shapes answers, by level. */
function MemoryDrawer({ me, brand, version, bump, onClose, openPage }) {
  const [m, setM] = useState(null)
  const load = () => api.get(`/memory?brand_id=${brand.id}`).then(setM)
  useEffect(() => { load() }, [brand.id, version])
  const defs = me.setting_defs

  const del = async (s) => { await api.del(`/settings/${s.id}`); load(); bump() }
  const Item = ({ s, readOnly }) => (
    <li className="mem-item">
      <div><span className="muted small">{defs[s.key]?.label}</span>{Array.isArray(s.value) ? <ul className="mem-list">{s.value.map((v) => <li key={v}>{v}</li>)}</ul> : <div>{fmt(s.value)}</div>}
        {s.origin === 'chat' && <span className="origin">saved from chat</span>}</div>
      {!readOnly && <button className="link danger" onClick={() => del(s)}>Delete</button>}
    </li>
  )
  return (
    <div className="drawer">
      <div className="drawer-head"><h2>What I know</h2><button className="link" onClick={onClose}>Close</button></div>
      {!m ? <p className="muted">Loading…</p> : (
        <div className="drawer-body">
          <p className="muted small">Everything below is used in your answers. Nothing gets saved unless you save it. Deleting removes it for good.</p>
          <section>
            <h3>🔒 Brand: {m.brand.name}</h3>
            <p className="muted small">Shared across your organisation. Edit in Knowledge → Brand.</p>
            <ul>{m.brand.settings.map((s) => <Item key={s.id} s={s} readOnly />)}</ul>
          </section>
          <section>
            <h3>👤 About you <button className="link" onClick={() => { openPage('preferences'); onClose() }}>Edit</button></h3>
            <ul>{m.personal.length ? m.personal.map((s) => <Item key={s.id} s={s} />) : <li className="muted">Nothing saved.</li>}</ul>
          </section>
          {m.projects.map((p) => (
            <section key={p.id}>
              <h3>📁 {p.name} <button className="link" onClick={() => { openPage('projects'); onClose() }}>Edit</button></h3>
              <ul>{p.settings.length ? p.settings.map((s) => <Item key={s.id} s={s} />) : <li className="muted">Nothing saved.</li>}</ul>
            </section>
          ))}
          <section>
            <h3>Not stored</h3>
            <ul>{m.not_stored.map((x) => <li key={x} className="muted">✕ {x}</li>)}</ul>
          </section>
        </div>
      )}
    </div>
  )
}
