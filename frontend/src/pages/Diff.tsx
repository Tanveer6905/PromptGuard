import { useEffect, useRef, useState } from 'react'
import { ChevronDown, Clock3, Download, LoaderCircle, Play, RefreshCw, RotateCcw } from 'lucide-react'
import { comparison, errorMessage, replay } from '../api'
import type { DiffReport, Suite } from '../contracts'
import { presets, short, timestamp } from '../format'
import { Compare } from './Compare'
import { GateSummary } from '../components/GateSummary'
import { CaseTable } from '../components/CaseTable'

function download(report: DiffReport) {
  const file = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(file)
  link.download = report.slug + '-' + short(report.candidate.run_id) + '.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}

export function Diff({
  pairs,
  pair,
  baseline,
  choose,
  replayed,
}: {
  pairs: Suite[]
  pair: Suite
  baseline: string
  choose: (pair: Suite, baseline?: string) => void
  replayed: (id: string) => void
}) {
  const [data, setData] = useState<DiffReport>()
  const [error, setError] = useState('')
  const [replayError, setReplayError] = useState('')
  const [retry, setRetry] = useState(0)
  const [running, setRunning] = useState(false)
  const [options, setOptions] = useState(false)
  const menu = useRef<HTMLDivElement>(null)
  const id = pair.candidate.run_id
  const report = data?.candidate.run_id === id && data.baseline.run_id === baseline ? data : null
  const canReplay = presets.has(pair.slug) && pair.revision === 1

  useEffect(() => {
    const controller = new AbortController()
    setError('')
    setReplayError('')
    comparison(id, baseline, controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) setData(value)
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(errorMessage(reason))
      })
    return () => controller.abort()
  }, [id, baseline, retry])
  useEffect(() => {
    if (!options) return
    function outside(event: PointerEvent) {
      if (!menu.current?.contains(event.target as Node)) setOptions(false)
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') setOptions(false)
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [options])

  async function run(version: 'v1' | 'v2') {
    setOptions(false)
    setRunning(true)
    setReplayError('')
    try {
      const result = await replay(pair, version)
      replayed(result.summary.run_id)
    } catch (reason) {
      setReplayError(errorMessage(reason))
    } finally {
      setRunning(false)
    }
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Evaluation dashboard</h1>
          <time dateTime={pair.created_at}>
            <Clock3 size={14} />
            Run on {timestamp(pair.created_at)}
          </time>
        </div>
        <div className="actions">
          <button className="secondary" disabled={!report} onClick={() => report && download(report)}>
            <Download />
            Export JSON
          </button>
          <div className="split" ref={menu}>
            <button className="primary" onClick={() => run('v2')} disabled={running || !canReplay}>
              {running ? <LoaderCircle className="spin" /> : <Play fill="currentColor" />}
              {running ? 'Replaying…' : 'Run Replay'}
            </button>
            <button
              className="primary options"
              aria-label="Replay options"
              aria-expanded={options}
              disabled={running || !canReplay}
              onClick={() => setOptions(!options)}
            >
              <ChevronDown />
            </button>
            {options && (
              <div className="menu panel">
                <button onClick={() => run('v2')}>
                  <Play size={16} />
                  Replay candidate (v2)
                </button>
                <button onClick={() => run('v1')}>
                  <RotateCcw size={16} />
                  Replay control (v1)
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
      <Compare pairs={pairs} pair={pair} baseline={baseline} choose={choose} />
      {!canReplay && <p>Replay is available for bundled suite revisions only.</p>}
      {replayError && (
        <p role="alert" className="negative">
          Replay failed. {replayError}
        </p>
      )}
      {error ? (
        <div className="panel state" role="alert">
          <h2>Could not load this diff</h2>
          <p>{error}</p>
          <button className="secondary" onClick={() => setRetry((n) => n + 1)}>
            <RefreshCw />
            Retry
          </button>
        </div>
      ) : !report ? (
        <div className="panel state" role="status">
          <LoaderCircle className="spin" />
          Loading comparison…
        </div>
      ) : !report.cases.length ? (
        <div className="panel state">
          <h2>No case results</h2>
        </div>
      ) : (
        <>
          <GateSummary report={report} />
          <CaseTable key={id + baseline} report={report} />
        </>
      )}
    </>
  )
}
