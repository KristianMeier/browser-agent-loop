// Alt, frontenden ved om API'et, står her. Typerne svarer til tabellerne i server/schema.sql.
import { useEffect, useState } from 'react'

export type Task = {
  id: string
  category: string
  goal: string
  start_url: string
  expect: 'answer' | 'fail'
  why: string
}

export type Model = { id: string; name: string; note: string }

export type Info = { ai_available: boolean; models: Model[]; max_steps: number; tasks: Task[] }

/** box er [venstre, top, bredde, højde] i pixels på screenshottet. */
export type Element = { id: number; role: string; name: string; box: [number, number, number, number] }

export type Step = {
  number: number
  url: string
  title: string
  observation: string
  elements: Element[]
  note: string
  tool: string | null
  args: Record<string, unknown>
  result: string
  ok: boolean
  safety_events: { kind: string; allowed: boolean; detail: string }[]
  verification: { evidence_found_verbatim: boolean; answers_goal: boolean; reason: string } | null
  has_screenshot: boolean
}

export type Run = {
  id: number
  goal: string
  mode: 'demo' | 'ai'
  model: string | null
  status: 'running' | 'done' | 'fail'
  answer: string | null
  evidence: string | null
  reason: string | null
  input_tokens: number
  output_tokens: number
  cost_usd: number
  seconds: number | null
}

export type RunWithSteps = Run & { steps: Step[] }

export type NewRun = { mode: 'demo' | 'ai'; model?: string; task_id?: string; goal?: string; start_url?: string }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new Error('Kan ikke få forbindelse til serveren. Tjek med docker compose ps, om containerne kører.')
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new Error(
      typeof body?.detail === 'string'
        ? body.detail
        : `API’et svarede med fejl ${res.status}. Se årsagen med docker compose logs api.`,
    )
  }
  return res.json()
}

export const getInfo = () => request<Info>('/api/info')
export const getRuns = () => request<Run[]>('/api/runs')
export const getRun = (id: number) => request<RunWithSteps>(`/api/runs/${id}`)
export const startRun = (run: NewRun) =>
  request<{ id: number }>('/api/runs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(run),
  })
export const screenshotUrl = (runId: number, step: number) => `/api/runs/${runId}/steps/${step}/screenshot`

/** Henter en kørsel og spørger igen hvert halve sekund, så længe agenten arbejder. */
export function useRun(id: number | null) {
  const [run, setRun] = useState<RunWithSteps | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setRun(null)
    setError(null)
    if (id === null) return
    let stopped = false
    let timer = 0
    const poll = async () => {
      try {
        const next = await getRun(id)
        if (stopped) return
        setRun(next)
        setError(null)
        if (next.status === 'running') timer = window.setTimeout(poll, 500)
      } catch (e) {
        if (!stopped) setError((e as Error).message)
      }
    }
    poll()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [id])

  return { run, error }
}
