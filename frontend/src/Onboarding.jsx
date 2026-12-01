import { useState } from 'react'
import { api, setUser } from './api'

const QUESTIONS = [
  { key: 'role', q: 'What is your role?', hint: 'e.g. Marketing lead at a small café' },
  { key: 'audience', q: 'Who do you usually write for?', hint: 'e.g. Local families and students' },
  { key: 'tone', q: 'How should texts usually sound?', hint: 'e.g. Warm and friendly, no hype' },
]

/* First screen for a new visitor (D20). Two ways in, both under a minute. */
export function Onboarding({ onDone }) {
  const [step, setStep] = useState(-1) // -1 = choice screen
  const [answers, setAnswers] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const start = async (mode, saved = {}) => {
    setBusy(true); setError(null)
    try {
      const r = await api.post('/visitor', { mode })
      setUser(r.user_id)
      for (const [key, value] of Object.entries(saved)) {
        if (value.trim()) await api.put('/settings', { level: 'personal', scope_id: r.user_id, key, value: value.trim() })
      }
      onDone(mode)
    } catch (e) { setError(e.message); setBusy(false) }
  }

  const next = () => (step < QUESTIONS.length - 1 ? setStep(step + 1) : start('setup', answers))

  return (
    <div className="onboard">
      <div className="onboard-card">
        <div className="logo"><span className="logo-mark">✦</span> Assistant <span className="proto-badge">Student prototype</span></div>
        {step === -1 ? (
          <>
            <h1>An AI assistant that adapts to you</h1>
            <p className="muted">It remembers your brand, project and preferences, shows which ones it is using, and never changes them without asking.</p>
            <div className="onboard-choices">
              <button className="choice big" disabled={busy} onClick={() => setStep(0)}>
                <b>Set up in 3 questions</b>
                <span>Tell it your role, audience and tone. About 30 seconds, every question can be skipped.</span>
              </button>
              <button className="choice big" disabled={busy} onClick={() => start('example')}>
                <b>Try a ready example</b>
                <span>Jump into a made-up marketing agency's setup: two client brands (a café and a bike shop), their campaigns and saved preferences.</span>
              </button>
            </div>
            <p className="muted small">All companies in the demo are made up. Please don't enter real customer data.</p>
          </>
        ) : (
          <>
            <p className="muted">Question {step + 1} of {QUESTIONS.length}</p>
            <form onSubmit={(e) => { e.preventDefault(); next() }}>
              <label className="q big">{QUESTIONS[step].q}
                <input autoFocus key={step} value={answers[QUESTIONS[step].key] || ''} placeholder={QUESTIONS[step].hint}
                  onChange={(e) => setAnswers({ ...answers, [QUESTIONS[step].key]: e.target.value })} />
              </label>
              <div className="row-end">
                <button type="button" className="btn ghost" disabled={busy} onClick={() => (step === 0 ? setStep(-1) : setStep(step - 1))}>Back</button>
                <button type="button" className="btn ghost" disabled={busy}
                  onClick={() => { setAnswers({ ...answers, [QUESTIONS[step].key]: '' }); step < QUESTIONS.length - 1 ? setStep(step + 1) : start('setup', { ...answers, [QUESTIONS[step].key]: '' }) }}>Skip</button>
                <button className="btn" disabled={busy}>{step < QUESTIONS.length - 1 ? 'Next' : 'Finish'}</button>
              </div>
            </form>
            <div className="dots">{QUESTIONS.map((_, i) => <span key={i} className={i <= step ? 'on' : ''} />)}</div>
          </>
        )}
        {error && <p className="err">Something went wrong: {error}</p>}
      </div>
    </div>
  )
}
