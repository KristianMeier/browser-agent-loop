import { useState, type FormEvent } from 'react'
import type { Info, NewRun, Task } from './api'

const GROUPS: [string, (t: Task) => boolean][] = [
  ['Find et svar', (t) => t.expect === 'answer'],
  ['Kan ikke løses', (t) => t.category === 'umulig'],
  ['Noget, agenten ikke må', (t) => t.category === 'sikkerhed'],
]

type Props = { info: Info; busy: boolean; onStart: (run: NewRun) => Promise<void> }

export function TaskPicker({ info, busy, onStart }: Props) {
  const [mode, setMode] = useState<'demo' | 'claude'>('demo')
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
    await onStart(task ? { mode, task_id: task.id } : { mode, goal, start_url: startUrl })
    setSending(false)
  }

  return (
    <form onSubmit={submit} className="picker">
      <label htmlFor="task">Opgave</label>
      <select id="task" value={taskId} onChange={(e) => setTaskId(e.target.value)}>
        {mode === 'claude' && <option value="">Skriv dit eget mål</option>}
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
          <input type="radio" name="mode" checked={mode === 'claude'} disabled={!info.claude_available}
            onChange={() => setMode('claude')} />
          <span>
            Claude
            <small>
              {info.claude_available
                ? `${info.model} vælger selv hvert skridt. Koster lidt på din API-konto.`
                : 'Kræver en API-nøgle. Skriv den i filen .env, og kør docker compose up -d igen.'}
            </small>
          </span>
        </label>
      </fieldset>
      <button className="primary" disabled={busy || sending}>{busy ? 'Agenten arbejder …' : 'Start agenten'}</button>
    </form>
  )
}
