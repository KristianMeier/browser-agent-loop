// Afspilleren: går gennem en kørsel ét trin ad gangen (ser, tænker, handler, næste skridt).
import { useEffect, useState, type ReactNode } from 'react'
import { screenshotUrl, type RunWithSteps, type Step } from './api'
import { chosenElement, denied, describeAction, rawCall } from './words'

const PHASES = ['see', 'think', 'act'] as const
type Phase = (typeof PHASES)[number]
const NAMES: Record<Phase, string> = { see: 'Ser', think: 'Tænker', act: 'Handler' }
const AUTOPLAY_MS = 2600

export function Player({ run }: { run: RunWithSteps }) {
  // position tæller trin på tværs af skridt: 0 = skridt 1 ser, 1 = skridt 1 tænker osv.
  // Når agenten er færdig, kommer der én position mere til sidst: resultatet.
  const [position, setPosition] = useState(0)
  const [playing, setPlaying] = useState(false)
  const { steps } = run
  const finished = run.status !== 'running'
  const last = steps.length * 3 - (finished ? 0 : 1)
  const atResult = finished && position >= steps.length * 3
  const step = steps[Math.min(Math.floor(position / 3), steps.length - 1)]
  const phase = atResult ? 'act' : PHASES[position % 3]

  useEffect(() => {
    if (!playing) return
    if (position >= last) {
      if (finished) setPlaying(false)
      return // agenten er ikke nået længere endnu, så vent på næste skridt
    }
    const timer = setTimeout(() => setPosition(position + 1), AUTOPLAY_MS)
    return () => clearTimeout(timer)
  }, [playing, position, last, finished])

  const go = (to: number) => {
    setPlaying(false)
    setPosition(Math.max(0, Math.min(to, last)))
  }

  if (!step) {
    return (
      <section>
        <h1>{run.goal}</h1>
        {finished ? <Result run={run} /> : <p role="status">Agenten starter browseren …</p>}
      </section>
    )
  }

  return (
    <section>
      <h1>{run.goal}</h1>
      <ol className="strip" aria-label="Skridt i kørslen">
        {steps.map((s, i) => (
          <li key={s.number}>
            <button className={denied(s) ? 'denied' : undefined} onClick={() => go(i * 3)}
              aria-current={!atResult && s === step ? 'step' : undefined}>
              Skridt {s.number}
              {denied(s) && <span className="sr">, stoppet af en sikkerhedsregel</span>}
            </button>
          </li>
        ))}
        <li>
          {finished ? (
            <button aria-current={atResult ? 'step' : undefined} onClick={() => go(last)}>Resultat</button>
          ) : (
            <span role="status">Agenten arbejder …</span>
          )}
        </li>
      </ol>

      <div className="stage">
        <Screen runId={run.id} step={step} phase={phase} />
        <div className="side">
          <div className="controls">
            <button onClick={() => go(position - 1)} disabled={position === 0}>Tilbage</button>
            <button className="primary" onClick={() => go(position + 1)} disabled={position >= last}>Næste</button>
            <button onClick={() => setPlaying(!playing)} disabled={atResult}>{playing ? 'Pause' : 'Afspil'}</button>
          </div>
          {atResult ? <Result run={run} /> : <Phases step={step} phase={phase} demo={run.mode === 'demo'} />}
        </div>
      </div>

      <details className="raw">
        <summary>Se den tekst, agenten fik om siden i skridt {step.number}</summary>
        <pre>{step.observation}</pre>
      </details>
    </section>
  )
}

/** Screenshottet med de numre, agenten ser. Placeringen kommer fra kolonnen elements i databasen. */
function Screen({ runId, step, phase }: { runId: number; step: Step; phase: Phase }) {
  const [size, setSize] = useState({ w: 960, h: 700 })
  const chosen = chosenElement(step)
  return (
    <figure className={`screen ${phase}`}>
      <figcaption>{step.url}</figcaption>
      <div className="shot">
        {step.has_screenshot && (
          <img src={screenshotUrl(runId, step.number)} alt={`Browseren i skridt ${step.number}: ${step.title}`}
            onLoad={(e) => setSize({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} />
        )}
        <div aria-hidden="true">
          {step.elements.map((el) => {
            const [x, y, w, h] = el.box
            const style = {
              left: `${(x / size.w) * 100}%`,
              top: `${(y / size.h) * 100}%`,
              width: `${(w / size.w) * 100}%`,
              height: `${(h / size.h) * 100}%`,
            }
            return (
              <span key={el.id} className={el === chosen ? 'tag chosen' : 'tag'} style={style}>
                <b>{el.id}</b>
              </span>
            )
          })}
        </div>
      </div>
    </figure>
  )
}

function Phases({ step, phase, demo }: { step: Step; phase: Phase; demo: boolean }) {
  const reached = PHASES.indexOf(phase)
  const content: Record<Phase, ReactNode> = {
    see: <See step={step} />,
    think: <Think step={step} demo={demo} />,
    act: <Act step={step} demo={demo} />,
  }
  return (
    <ol className="phases" aria-live="polite">
      {PHASES.map((p, i) => (
        <li key={p} className={`${p}${i === reached ? ' now' : ''}${i > reached ? ' later' : ''}`}
          aria-current={i === reached ? 'step' : undefined}>
          <h2>{NAMES[p]}</h2>
          {i <= reached && content[p]}
        </li>
      ))}
    </ol>
  )
}

function See({ step }: { step: Step }) {
  const n = step.elements.length
  return (
    <p>
      Agenten er på siden “{step.title}”. Den får siden som tekst, hvor {n === 1 ? 'ét element' : `${n} elementer`} har
      fået et nummer.
    </p>
  )
}

function Think({ step, demo }: { step: Step; demo: boolean }) {
  if (!step.note) {
    return (
      <p>
        {step.tool === 'done' && 'Agenten mener, at den har svaret, og finder et bevis på siden.'}
        {step.tool === 'fail' && 'Agenten vurderer, at målet ikke kan nås.'}
        {step.tool !== 'done' && step.tool !== 'fail' && 'Agenten skrev ingen note.'}
      </p>
    )
  }
  return (
    <>
      <blockquote>{step.note}</blockquote>
      <p className="hint">
        Agenten glemmer siden bagefter. Noten er det eneste, den tager med sig.
        {demo && ' I demoen er noten skrevet på forhånd.'}
      </p>
    </>
  )
}

function Act({ step, demo }: { step: Step; demo: boolean }) {
  const stopped = step.safety_events.filter((e) => !e.allowed)
  const ending = step.tool === 'done' || step.tool === 'fail'
  const check = step.verification
  return (
    <>
      <p>{describeAction(step)}.</p>
      <code>{rawCall(step)}</code>
      {stopped.map((e, i) => (
        <p key={i} className="stopped">
          <strong>Stoppet af en sikkerhedsregel:</strong> {e.detail}.
        </p>
      ))}
      {!stopped.length && !ending && <p className={step.ok ? 'hint' : 'stopped'}>{step.result}</p>}
      {check && (
        <p className={step.ok ? 'hint' : 'stopped'}>
          Svaret bliver kontrolleret, før det godkendes. Beviset “{String(step.args.evidence)}”{' '}
          {check.evidence_found_verbatim ? 'står ordret på siden.' : 'blev ikke fundet ordret på siden.'}
          {!demo && ` ${check.reason}`}
        </p>
      )}
    </>
  )
}

function price(usd: number) {
  if (!usd) return 'Prisen blev ikke oplyst.'
  return `Det kostede ${(usd * 100).toLocaleString('da-DK', { maximumSignificantDigits: 2 })} amerikanske cent.`
}

function Result({ run }: { run: RunWithSteps }) {
  const done = run.status === 'done'
  const n = (x: number) => x.toLocaleString('da-DK', { maximumFractionDigits: 1 })
  return (
    <div className={done ? 'result' : 'result gave-up'}>
      <h2>{done ? 'Agenten fandt svaret' : 'Agenten gav op'}</h2>
      <p className="answer">{done ? run.answer : run.reason}</p>
      {done && <p>Beviset på siden: “{run.evidence}”</p>}
      <p className="hint">
        {run.steps.length} skridt{run.seconds !== null && ` på ${n(run.seconds)} sekunder`}.
        {run.mode === 'ai'
          ? ` ${run.model} læste ${n(run.input_tokens)} tokens og skrev ${n(run.output_tokens)}. ${price(run.cost_usd)}`
          : ' Det var en demo, så der blev ikke kaldt en AI-model.'}
      </p>
    </div>
  )
}
