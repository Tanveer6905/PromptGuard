import { useState } from 'react'
import { Braces, Check, CircleCheck, CircleX, Copy, ListChecks } from 'lucide-react'
import type { Attempt, CaseDiff, Check as Finding, DiffReport, Kind, Score } from '../contracts'
import { checkNames, diagnostics, issue, number, percent } from '../format'
import { Modal } from './Modal'

function CheckCell({ check }: { check?: Finding }) {
  if (!check) return <td>—</td>
  return (
    <td>
      <span className={check.passed ? 'positive' : 'negative'}>
        {check.passed ? 'Pass' : issue(check)}
      </span>
      {check.actual !== null && (
        <small>
          {number(check.actual)} / {number(check.limit!)} {check.kind === 'latency' ? 'ms' : 'tokens'}
        </small>
      )}
      {check.path && <code>{check.path}</code>}
      {!check.passed && ['api_key', 'email', 'forbidden'].includes(check.kind) && (
        <small>Matched value redacted</small>
      )}
    </td>
  )
}

function Rubric({ attempt }: { attempt: Attempt }) {
  return (
    <td className={attempt.tier2 === 'fail' ? 'negative' : attempt.tier2 === 'pass' ? 'positive' : ''}>
      {{ disabled: 'Disabled', skipped: 'Skipped', pass: 'Pass', fail: 'Fail' }[attempt.tier2]}
      {attempt.tier2 === 'skipped' && <small>Tier 1 failed</small>}
      {attempt.rubric_id && <code>{attempt.rubric_id}</code>}
    </td>
  )
}

function ScoreCard({ title, score }: { title: string; score: Score }) {
  return (
    <div className="trace-score">
      <h3>{title}</h3>
      <strong>{percent(score)}</strong> pass@{score.k}
      <small>
        {score.c}/{score.n} attempts passed
      </small>
      <small>Policy threshold {number(score.min_pass_at_k_bps / 100)}%</small>
    </div>
  )
}

function checks(a: Attempt, b: Attempt): Kind[] {
  return [...new Set([...a.tier1, ...b.tier1].map((c) => c.kind))]
}

export function AttemptDiff({
  row,
  report,
  title,
  close,
}: {
  row: CaseDiff
  report: DiffReport
  title: string
  close: () => void
}) {
  const [index, setIndex] = useState(() =>
    Math.max(
      0,
      row.candidate.attempts.findIndex((a) => !a.passed),
    ),
  )
  const [json, setJson] = useState(false)
  const [copied, setCopied] = useState('')
  const a = row.baseline.attempts[index]!
  const b = row.candidate.attempts[index]!
  const text = JSON.stringify(row, null, 2)

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied('Copied')
    } catch {
      setJson(true)
      setCopied('Select JSON to copy')
    }
  }

  return (
    <Modal title="Case trace" close={close} wide>
      <div className="trace">
        <div className="trace-title">
          <h2>{title}</h2>
          <code>{row.case_id}</code>
        </div>
        <div className="tags">
          {row.reasons.includes('regression') && <span className="tag issue">Regression</span>}
          {row.reasons.includes('policy') && <span className="tag issue">Policy failure</span>}
          {!row.reasons.length && <span className="positive">No regression</span>}
          {diagnostics(row.candidate).map((item) => (
            <span className="tag" key={item}>
              {item}
            </span>
          ))}
        </div>
        <div className="trace-scores">
          <ScoreCard title={'Baseline ' + report.baseline.label} score={row.baseline.score} />
          <ScoreCard title={'Candidate ' + report.candidate.label} score={row.candidate.score} />
        </div>
        <div className="trace-actions">
          <div className="switch">
            <button aria-pressed={!json} onClick={() => setJson(false)}>
              <ListChecks size={16} />
              Checks
            </button>
            <button aria-pressed={json} onClick={() => setJson(true)}>
              <Braces size={16} />
              JSON
            </button>
          </div>
          <button className="secondary" onClick={copy}>
            {copied === 'Copied' ? <Check /> : <Copy />}
            {copied || 'Copy JSON'}
          </button>
        </div>
        {json ? (
          <pre tabIndex={0}>{text}</pre>
        ) : (
          <>
            <h3>
              Attempt {b.attempt} of {row.candidate.attempts.length}
            </h3>
            {row.candidate.attempts.length > 1 && (
              <div className="attempts">
                {row.candidate.attempts.map((item, i) => (
                  <button
                    key={item.attempt}
                    aria-label={'Attempt ' + item.attempt + ' ' + (item.passed ? 'passed' : 'failed')}
                    aria-pressed={index === i}
                    onClick={() => setIndex(i)}
                  >
                    {item.passed ? (
                      <CircleCheck className="positive" />
                    ) : (
                      <CircleX className="negative" />
                    )}
                    {item.attempt}
                  </button>
                ))}
              </div>
            )}
            <table className="trace-table">
              <thead>
                <tr>
                  <th>Tier 1 check</th>
                  <th>Baseline</th>
                  <th>Candidate</th>
                </tr>
              </thead>
              <tbody>
                {checks(a, b).map((kind) => (
                  <tr key={kind}>
                    <th>{checkNames[kind]}</th>
                    <CheckCell check={a.tier1.find((c) => c.kind === kind)} />
                    <CheckCell check={b.tier1.find((c) => c.kind === kind)} />
                  </tr>
                ))}
                <tr>
                  <th>Tier 2 rubric</th>
                  <Rubric attempt={a} />
                  <Rubric attempt={b} />
                </tr>
              </tbody>
            </table>
            <h3>Recorded usage</h3>
            <table className="trace-table">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Baseline</th>
                  <th>Candidate</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th>Latency</th>
                  <td>{number(a.latency_ms)} ms</td>
                  <td>{number(b.latency_ms)} ms</td>
                </tr>
                <tr>
                  <th>Input tokens</th>
                  <td>{a.input_tokens}</td>
                  <td>{b.input_tokens}</td>
                </tr>
                <tr>
                  <th>Output tokens</th>
                  <td>{a.output_tokens}</td>
                  <td>{b.output_tokens}</td>
                </tr>
              </tbody>
            </table>
          </>
        )}
      </div>
    </Modal>
  )
}
