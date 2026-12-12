import { useCallback, useEffect, useState } from 'react'
import { getInfo, getRuns, startRun, useRun, type Info, type NewRun, type Run } from './api'
import { HowItWorks } from './HowItWorks'
import { Player } from './Player'
import { TaskPicker } from './TaskPicker'

// Adressen bestemmer, hvad der vises: #/, #/koersel/12 eller #/saadan
function useHash() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  return hash
}

export function App() {
  const hash = useHash()
  const runId = Number(hash.match(/^#\/koersel\/(\d+)$/)?.[1]) || null
  const showHow = hash === '#/saadan'

  return (
    <>
      <header className="top">
        <a className="brand" href="#/">Browser-agenten</a>
        <nav>
          <a href="#/" aria-current={showHow ? undefined : 'page'}>Prøv agenten</a>
          <a href="#/saadan" aria-current={showHow ? 'page' : undefined}>Sådan virker det</a>
        </nav>
      </header>
      {showHow ? <HowItWorks /> : <Workbench runId={runId} />}
    </>
  )
}

const STATUS = { done: 'Fandt svaret', fail: 'Gav op', running: 'I gang' }

function Workbench({ runId }: { runId: number | null }) {
  const [info, setInfo] = useState<Info | null>(null)
  const [runs, setRuns] = useState<Run[]>([])
  const [error, setError] = useState<string | null>(null)
  const { run, error: runError } = useRun(runId)

  const refresh = useCallback(() => getRuns().then(setRuns, (e) => setError(e.message)), [])
  useEffect(() => {
    getInfo().then(setInfo, (e) => setError(e.message))
  }, [])
  useEffect(() => {
    scrollTo(0, 0)
  }, [runId])
  useEffect(() => {
    refresh()
  }, [refresh, run?.status])

  const start = async (newRun: NewRun) => {
    setError(null)
    try {
      const { id } = await startRun(newRun)
      location.hash = `#/koersel/${id}`
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const message = error ?? runError
  return (
    <main className="bench">
      <aside>
        {info && <TaskPicker info={info} busy={run?.status === 'running'} onStart={start} />}
        {runs.length > 0 && (
          <section className="history">
            <h2>Tidligere kørsler</h2>
            <ul>
              {runs.slice(0, 8).map((r) => (
                <li key={r.id}>
                  <a href={`#/koersel/${r.id}`} aria-current={r.id === runId ? 'page' : undefined}>
                    <span>{r.goal}</span>
                    <small>{STATUS[r.status]}{r.model && `, med ${r.model.split('/')[1]}`}</small>
                  </a>
                </li>
              ))}
            </ul>
          </section>
        )}
      </aside>
      <div className="main">
        {message && <p className="error" role="alert">{message}</p>}
        {run ? <Player key={run.id} run={run} /> : runId === null ? <Welcome /> : !runError && <p>Henter kørslen …</p>}
      </div>
    </main>
  )
}

function Welcome() {
  return (
    <section className="welcome">
      <h1>Se, hvordan en AI-agent finder et svar i en browser</h1>
      <p>
        Du giver agenten et mål. Den åbner en rigtig browser og gentager tre trin, til den har svaret eller må give op.
      </p>
      <dl className="loop">
        <div className="see">
          <dt>Ser</dt>
          <dd>Siden bliver lavet om til tekst. Alt, der kan klikkes på, får et nummer.</dd>
        </div>
        <div className="think">
          <dt>Tænker</dt>
          <dd>Agenten læser teksten, skriver en note til sig selv og vælger ét næste skridt.</dd>
        </div>
        <div className="act">
          <dt>Handler</dt>
          <dd>Koden tjekker, at skridtet er tilladt, og udfører det i browseren.</dd>
        </div>
      </dl>
      <p>Vælg en opgave, og start agenten. Så kan du gå gennem kørslen trin for trin i dit eget tempo.</p>
    </section>
  )
}
