// Oversætter agentens værktøjskald til almindeligt dansk.
import type { Element, Step } from './api'

const ROLES: Record<string, string> = {
  link: 'linket',
  button: 'knappen',
  searchbox: 'søgefeltet',
  textbox: 'feltet',
  combobox: 'listen',
  checkbox: 'afkrydsningsfeltet',
}

export function chosenElement(step: Step): Element | undefined {
  return step.elements.find((e) => e.id === step.args.element_id)
}

export function describeAction(step: Step): string {
  const el = chosenElement(step)
  const target = el ? `${ROLES[el.role] ?? el.role} “${el.name}”` : 'et element'
  const { text, url, direction, question, answer } = step.args
  switch (step.tool) {
    case 'click':
      return `Vil klikke på ${target}`
    case 'type':
      return `Vil ${el?.role === 'combobox' ? 'vælge' : 'skrive'} “${text}” i ${target}`
    case 'navigate':
      return `Vil åbne adressen ${url}`
    case 'go_back':
      return 'Vil gå tilbage til den forrige side'
    case 'scroll':
      return `Vil scrolle ${direction === 'up' ? 'op' : 'ned'}`
    case 'extract':
      return `Vil have hele siden læst og spørger: “${question}”`
    case 'done':
      return `Afleverer svaret “${answer}”`
    case 'fail':
      return 'Giver op'
    default:
      return 'Valgte ikke et gyldigt værktøj'
  }
}

/** Værktøjskaldet, som det ser ud i koden. */
export function rawCall(step: Step): string {
  const args = Object.entries(step.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`)
  return `${step.tool ?? 'intet'}(${args.join(', ')})`
}

/** Blev noget i skridtet stoppet af en sikkerhedsregel? */
export const denied = (step: Step) => step.safety_events.some((e) => !e.allowed)
