export interface RunSummary {
  run_id: string
  label: string
  passed_cases: number
  total_cases: number
}

export interface Suite {
  version: 1
  suite_id: string
  slug: string
  revision: number
  created_at: string
  baseline: RunSummary
  candidate: RunSummary
}

export type Kind = 'schema' | 'tools' | 'forbidden' | 'email' | 'api_key' | 'latency' | 'tokens'

export interface Check {
  kind: Kind
  passed: boolean
  path: string | null
  actual: number | null
  limit: number | null
}

export interface Attempt {
  case_id: string
  attempt: number
  latency_ms: number
  input_tokens: number
  output_tokens: number
  tier1: Check[]
  rubric_id: string | null
  tier2: 'disabled' | 'skipped' | 'pass' | 'fail'
  passed: boolean
}

export interface Score {
  c: number
  n: number
  k: number
  numerator: number
  denominator: number
  min_pass_at_k_bps: number
  policy_passed: boolean
}

export interface Result {
  case_id: string
  score: Score
  attempts: Attempt[]
}

export interface Run {
  summary: RunSummary
  cases: Result[]
}

export interface CaseDiff {
  case_id: string
  baseline: Result
  candidate: Result
  reasons: ('regression' | 'policy')[]
}

export interface DiffReport extends Suite {
  cases: CaseDiff[]
  gate: 'pass' | 'fail'
}
