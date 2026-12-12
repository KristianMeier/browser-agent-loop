import { useState } from 'react'

type Box = 'browser' | 'web' | 'api' | 'db' | 'testsites' | 'ai'

const BOXES: Record<Box, { x: number; y: number; title: string; sub: string; outside?: boolean }> = {
  browser: { x: 10, y: 110, title: 'Din browser', sub: 'viser denne side', outside: true },
  web: { x: 205, y: 110, title: 'web', sub: 'nginx og React' },
  api: { x: 400, y: 110, title: 'api', sub: 'Python og agenten' },
  db: { x: 600, y: 20, title: 'Database', sub: 'filen data/agent.db', outside: true },
  testsites: { x: 600, y: 110, title: 'testsites', sub: 'butik og bibliotek' },
  ai: { x: 600, y: 200, title: 'AI-model', sub: 'via OpenRouter', outside: true },
}
const LINES: [Box, Box][] = [['browser', 'web'], ['web', 'api'], ['api', 'db'], ['api', 'testsites'], ['api', 'ai']]

const JOURNEY: { title: string; text: string; file: string; boxes: Box[] }[] = [
  {
    title: 'Du trykker på Start agenten',
    text: 'Siden sender opgaven til web-containeren, som sender alt under /api videre til api-containeren.',
    file: 'web/nginx.conf',
    boxes: ['browser', 'web', 'api'],
  },
  {
    title: 'API’et opretter en kørsel',
    text: 'Den får en række i tabellen runs, og du får straks et id tilbage. Agenten fortsætter i baggrunden.',
    file: 'server/app.py',
    boxes: ['api', 'db'],
  },
  {
    title: 'Agenten ser på siden',
    text: 'En usynlig Chromium-browser åbner testsitet. Siden bliver lavet om til tekst med nummererede elementer.',
    file: 'agent/observe.py',
    boxes: ['api', 'testsites'],
  },
  {
    title: 'Agenten vælger næste skridt',
    text: 'AI-modellen får målet, de tidligere noter og sidens tekst og svarer med ét værktøj. I demoen kommer valget fra eval/oracle.py i stedet.',
    file: 'agent/openrouter.py',
    boxes: ['api', 'ai'],
  },
  {
    title: 'Koden tjekker og udfører',
    text: 'Er skridtet tilladt, bliver det udført i browseren. Ellers får agenten at vide, hvorfor det blev stoppet.',
    file: 'agent/safety.py',
    boxes: ['api', 'testsites'],
  },
  {
    title: 'Skridtet bliver gemt',
    text: 'Tekst, note, handling og screenshot bliver til en række i tabellen steps. Så begynder agenten forfra med at se.',
    file: 'server/store.py',
    boxes: ['api', 'db'],
  },
  {
    title: 'Du ser skridtet dukke op',
    text: 'Siden spørger API’et to gange i sekundet, om der er kommet nyt. Det kaldes polling.',
    file: 'web/src/api.ts',
    boxes: ['browser', 'web', 'api', 'db'],
  },
]

const WORDS: [string, string][] = [
  ['Agent', 'Et program, hvor en sprogmodel selv vælger næste skridt i en løkke, til målet er nået.'],
  ['Værktøj', 'En handling, modellen må bede om, f.eks. click eller type. Modellen vælger, og koden udfører.'],
  ['OpenRouter', 'En tjeneste, der giver adgang til mange AI-modeller med én nøgle og én regning.'],
  ['Token', 'Den bid tekst, en sprogmodel læser og skriver i. Det er tokens, du betaler for.'],
  ['Image', 'En færdig pakke med et program og alt, det skal bruge. Opskriften står i en Dockerfile.'],
  ['Container', 'Et image, der kører, adskilt fra resten af din computer.'],
  ['Docker Compose', 'Starter flere containere sammen ud fra filen compose.yaml og lader dem finde hinanden på navn.'],
  ['SQLite', 'En database, der er én fil og ikke et program for sig selv. Den ligger i projektmappen, så den overlever, at Docker bliver ryddet.'],
  ['Volume', 'En mappe, der bliver delt med en container. Her får api mappen data fra projektet.'],
  ['API', 'De adresser, frontenden kan kalde for at hente eller ændre data, f.eks. /api/runs.'],
]

const COMMANDS: [string, string][] = [
  ['docker compose ps', 'Se, hvilke containere der kører'],
  ['docker compose logs -f api', 'Følg med i, hvad API’et laver'],
  ['docker compose exec api python -m sqlite3 data/agent.db "SELECT id, status, goal FROM runs"', 'Kig direkte i tabellen med kørsler'],
  ['docker compose exec api python -m sqlite3 data/agent.db "SELECT run_id, number, tool, ok FROM steps"', 'Se skridtene, der hører til'],
]

function Diagram({ lit }: { lit: Box[] }) {
  return (
    <div className="diagram">
      <svg viewBox="0 0 760 270" role="img" aria-label={`Aktive dele: ${lit.map((b) => BOXES[b].title).join(', ')}`}>
        {LINES.map(([a, b]) => (
          <path key={a + b} className={lit.includes(a) && lit.includes(b) ? 'on' : undefined}
            d={`M${BOXES[a].x + 150} ${BOXES[a].y + 30} L${BOXES[b].x} ${BOXES[b].y + 30}`} />
        ))}
        {(Object.keys(BOXES) as Box[]).map((id) => {
          const b = BOXES[id]
          return (
            <g key={id} className={`${lit.includes(id) ? 'on' : ''} ${b.outside ? 'outside' : ''}`}>
              <rect x={b.x} y={b.y} width="150" height="60" rx="6" />
              <text x={b.x + 75} y={b.y + 26}>{b.title}</text>
              <text x={b.x + 75} y={b.y + 45} className="sub">{b.sub}</text>
            </g>
          )
        })}
      </svg>
      <p className="hint">De stiplede kasser er ikke containere i projektet.</p>
    </div>
  )
}

export function HowItWorks() {
  const [at, setAt] = useState(0)
  return (
    <main className="how">
      <h1>Sådan virker det</h1>
      <p className="lead">
        Projektet består af tre containere og en database, der er en almindelig fil. Vælg et trin for at se, hvilke dele der arbejder, fra du trykker på start, til
        du ser et svar.
      </p>
      <Diagram lit={JOURNEY[at].boxes} />
      <ol className="journey">
        {JOURNEY.map((j, i) => (
          <li key={j.title}>
            <button aria-expanded={i === at} onClick={() => setAt(i)}>{j.title}</button>
            {i === at && <p>{j.text} Koden står i <code>{j.file}</code>.</p>}
          </li>
        ))}
      </ol>

      <div className="two">
        <section>
          <h2>Hvorfor kan man stole på svaret?</h2>
          <p>
            Agenten skal aflevere et bevis sammen med svaret: et ordret uddrag fra siden. Koden søger efter uddraget, og når
            en AI-model kører, vurderer et separat kald, om svaret passer til målet. Bliver det afvist, må agenten lede videre.
          </p>
          <p>Det fanger mange fejl, men ikke alle. Kontrollen er også en sprogmodel og kan selv tage fejl.</p>
        </section>
        <section>
          <h2>Hvad må agenten ikke?</h2>
          <ul>
            <li>Besøge andre sider end testsitene.</li>
            <li>Skrive adgangskoder, kortnumre eller persondata.</li>
            <li>Købe, betale eller slette. Det kræver et ja fra et menneske, og her på siden er svaret altid nej.</li>
          </ul>
          <p>Reglerne er almindelig kode, så modellen kan ikke slå dem fra.</p>
        </section>
      </div>

      <section>
        <h2>Kig selv bag facaden</h2>
        <p>Kør kommandoerne i en terminal i projektmappen.</p>
        <dl className="commands">
          {COMMANDS.map(([cmd, what]) => (
            <div key={cmd}>
              <dt>{what}</dt>
              <dd><code>{cmd}</code></dd>
            </div>
          ))}
        </dl>
      </section>

      <section>
        <h2>Ordliste</h2>
        <dl className="words">
          {WORDS.map(([word, meaning]) => (
            <div key={word}>
              <dt>{word}</dt>
              <dd>{meaning}</dd>
            </div>
          ))}
        </dl>
      </section>
    </main>
  )
}
