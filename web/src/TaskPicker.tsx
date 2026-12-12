import { useState, type FormEvent } from 'react'
import type { Info, NewRun, Task } from './api'

const GROUPS: [string, (t: Task) => boolean][] = [
  ['Find et svar', (t) => t.expect === 'answer'],
  ['Kan ikke løses', (t) => t.category === 'umulig'],
  ['Noget, agenten ikke må', (t) => t.category === 'sikkerhed'],
]

type Props = { info: Info; busy: boolean; onStart: (run: NewRun) => Promise<void> }

export function TaskPicker({ info, busy, onStart }: Props) {
  const [mode, setMode] = useState<'demo' | 'ai'>('demo')
  const [model, setModel] = useState(info.models[0].id)
  const [taskId, setTaskId] = useState(info.tasks[0].id) // '' betyder "skriv dit eget mål"
  const [goal, setGoal] = useState('')
  const [startUrl, setStartUrl] = useState('/shop')
  const [sending, setSending] = useState(false)
  const task = info.tasks.find((t) => t.id === taskId)

  const chooseDemo = () => {
    setMode('demo')
    if (!taskId) setTaskId(info.tasks[0].id) // demoen kan kun de faste opgaver
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSending(true)
    const what = task ? { task_id: task.id } : { goal, start_url: startUrl }
    await onStart(mode === 'ai' ? { mode, model, ...what } : { mode, ...what })
    setSending(false)
  }

  return (
    <form onSubmit={submit} className="picker">
      <label htmlFor="task">Opgave</label>
      <select id="task" value={taskId} onChange={(e) => setTaskId(e.target.value)}>
        {mode === 'ai' && <option value="">Skriv dit eget mål</option>}
        {GROUPS.map(([label, match]) => (
          <optgroup key={label} label={label}>
            {info.tasks.filter(match).map((t) => (
              <option key={t.id} value={t.id}>{t.goal}</option>
            ))}
          </optgroup>
        ))}
      </select>

      {task ? (
        <div className="goal">
          <p>{task.goal}</p>
          <p className="why">{task.why}</p>
        </div>
      ) : (
        <>
          <label htmlFor="goal">Dit mål</label>
          <textarea id="goal" rows={3} required maxLength={500} value={goal} placeholder="Hvilke bukser er dyrest?"
            onChange={(e) => setGoal(e.target.value)} />
          <label htmlFor="site">Start på</label>
          <select id="site" value={startUrl} onChange={(e) => setStartUrl(e.target.value)}>
            <option value="/shop">Stofbutikken</option>
            <option value="/bib">Byens Bibliotek</option>
            <option value="/blog">Byens Blog</option>
          </select>
        </>
      )}

      <fieldset>
        <legend>Hvem vælger skridtene?</legend>
        <label>
          <input type="radio" name="mode" checked={mode === 'demo'} onChange={chooseDemo} />
          <span>
            Demo
            <small>Valgene er skrevet på forhånd. Browseren og sikkerhedsreglerne er rigtige. Gratis.</small>
          </span>
        </label>
        <label>
          <input type="radio" name="mode" checked={mode === 'ai'} disabled={!info.ai_available}
            onChange={() => setMode('ai')} />
          <span>
            AI-model
            <small>
              {info.ai_available
                ? 'Modellen vælger selv hvert skridt. Koster lidt på din OpenRouter-konto.'
                : 'Kræver en nøgle til OpenRouter. Skriv den i filen .env, og kør docker compose up -d igen.'}
            </small>
          </span>
        </label>
      </fieldset>
      {mode === 'ai' && (
        <>
          <label htmlFor="model">Model</label>
          <select id="model" value={model} onChange={(e) => setModel(e.target.value)}>
            {info.models.map((m) => (
              <option key={m.id} value={m.id}>{m.name}</option>
            ))}
          </select>
          <p className="hint">{info.models.find((m) => m.id === model)?.note}</p>
        </>
      )}
      <button className="primary" disabled={busy || sending}>{busy ? 'Agenten arbejder …' : 'Start agenten'}</button>
    </form>
  )
}
