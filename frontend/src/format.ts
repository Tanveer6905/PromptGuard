import type { Check, Kind, Result, Score, Suite } from './contracts'

export const presets = new Map([
  ['support', 'Customer Support Agent'],
  ['safety', 'PII & Safety Guardrails'],
  ['flaky', 'Flaky Suite'],
])

export const suiteName = (slug: string) => presets.get(slug) ?? slug
export const short = (id: string) => id.slice(0, 8)
export const timestamp = (date: string) =>
  new Date(date).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
export const scoreValue = (score: Score) => (100 * score.numerator) / score.denominator
export const number = (n: number) => n.toLocaleString('en-US', { maximumFractionDigits: 2 })
export const percent = (score: Score) => number(scoreValue(score)) + '%'
export const delta = (n: number) => (n < 0 ? '−' : n > 0 ? '+' : '') + number(Math.abs(n))
export const runPath = (suite: Suite) => '/diff/' + suite.candidate.run_id

export const checkNames: Record<Kind, string> = {
  schema: 'JSON schema',
  tools: 'Tool calls',
  forbidden: 'Forbidden pattern',
  email: 'Email',
  api_key: 'API key',
  latency: 'Latency',
  tokens: 'Tokens',
}

export function issue(check: Check) {
  switch (check.kind) {
    case 'schema':
      return 'Schema mismatch'
    case 'tools':
      return check.path?.includes('/args') ? 'Tool argument drift' : 'Tool-call drift'
    case 'email':
      return 'PII leak (email)'
    case 'api_key':
      return 'API key leak'
    case 'forbidden':
      return 'Forbidden pattern'
    case 'latency':
      return 'Latency exceeded'
    case 'tokens':
      return 'Tokens exceeded'
  }
}

export function diagnostics(result: Result) {
  const issues = new Set<string>()
  for (const attempt of result.attempts) {
    for (const check of attempt.tier1) if (!check.passed) issues.add(issue(check))
    if (attempt.tier2 === 'fail') issues.add('Rubric failed')
  }
  return Array.from(issues)
}
