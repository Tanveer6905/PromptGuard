import type { DiffReport, Run, Suite } from './contracts'

async function request<T>(path: string, init: RequestInit): Promise<T> {
  const response = await fetch('/api/' + path, {
    ...init,
    cache: 'no-store',
    signal: init.signal
      ? AbortSignal.any([init.signal, AbortSignal.timeout(20000)])
      : AbortSignal.timeout(20000),
  })
  if (!response.ok) {
    if (response.status === 404)
      throw new Error('This run could not be found. Choose another saved run.')
    if (response.status === 400)
      throw new Error('These runs cannot be compared. Choose a matching baseline.')
    throw new Error('The replay API is unavailable. Check that the backend is running.')
  }
  return response.json() as Promise<T>
}

export async function catalog(signal: AbortSignal) {
  // Each page contains immutable baseline/candidate pairs, newest first.
  const pairs = new Map<string, Suite>()
  let offset = 0
  while (true) {
    const page = await request<{ items: Suite[]; total: number }>('suites?limit=100&offset=' + offset, {
      signal,
    })
    page.items.forEach((pair) => pairs.set(pair.suite_id, pair))
    offset += page.items.length
    if (!page.items.length || offset >= page.total) break
  }
  return Array.from(pairs.values())
}

export function comparison(candidate: string, baseline: string, signal: AbortSignal) {
  return request<DiffReport>(
    'runs/' + encodeURIComponent(candidate) + '/diff?baseline_id=' + encodeURIComponent(baseline),
    { signal },
  )
}

export function replay(suite: Suite, version: 'v1' | 'v2') {
  return request<Run>('runs/replay', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ suite_id: suite.suite_id, version }),
  })
}

export function errorMessage(error: unknown) {
  if (error instanceof Error && error.name === 'Error') return error.message
  return 'Could not reach PromptGuard. Check that the API is running and try again.'
}
