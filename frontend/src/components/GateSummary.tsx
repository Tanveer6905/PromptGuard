import { CircleCheck, CircleX, Clock3, Coins, TrendingDown, TrendingUp, Minus } from 'lucide-react'
import type { Attempt, DiffReport } from '../contracts'
import { delta, number, scoreValue } from '../format'

const mean = (values: number[]) => values.reduce((sum, n) => sum + n, 0) / values.length

export function reliabilityLabel(report: DiffReport) {
  const ks = new Set(report.cases.map((c) => c.candidate.score.k))
  return ks.size === 1 ? 'pass@' + report.cases[0]!.candidate.score.k : 'pass@k'
}

function Budget({
  kind,
  current,
  before,
}: {
  kind: 'tokens' | 'latency'
  current: Attempt[]
  before: Attempt[]
}) {
  const latency = kind === 'latency'
  const average = (attempts: Attempt[]) =>
    mean(attempts.map((a) => (latency ? a.latency_ms : a.input_tokens + a.output_tokens)))
  const value = average(current)
  const diff = value - average(before)
  const checks = current.flatMap((a) => a.tier1.filter((c) => c.kind === kind))
  const failures = checks.filter((c) => !c.passed)
  const Indicator = latency ? Clock3 : Coins

  return (
    <article className={'metric panel ' + kind}>
      <h3>Avg. {kind}</h3>
      <div className="metric-body">
        <div className="metric-value">
          {number(value)}
          {latency && <small> ms</small>}
        </div>
        <div className="metric-art">
          <Indicator />
        </div>
      </div>
      <div className="metric-note">
        <span className={failures.length ? 'negative' : checks.length ? 'positive' : ''}>
          {failures.length ? 'Budget exceeded' : checks.length ? 'Within budget' : 'No budget set'}
        </span>
        <span className="dot-sep">·</span>{' '}
        {diff === 0 ? 'No change' : delta(diff) + (latency ? ' ms' : ' tokens')}
      </div>
    </article>
  )
}

export function GateSummary({ report }: { report: DiffReport }) {
  const failed = report.gate === 'fail'
  const regressions = report.cases.filter((row) => row.reasons.includes('regression')).length
  const average = (side: 'baseline' | 'candidate') =>
    mean(report.cases.map((c) => scoreValue(c[side].score)))
  const rate = average('candidate')
  const diff = rate - average('baseline')
  const Trend = diff < 0 ? TrendingDown : diff > 0 ? TrendingUp : Minus
  const before = report.cases.flatMap((c) => c.baseline.attempts)
  const current = report.cases.flatMap((c) => c.candidate.attempts)
  const GateIcon = failed ? CircleX : CircleCheck

  return (
    <section className="metrics" aria-label="Evaluation metrics">
      <article className={'metric gate ' + report.gate}>
        <h3>Gate status</h3>
        <div className="metric-body">
          <div className="metric-value">
            <GateIcon />
            {report.gate.toUpperCase()}
          </div>
        </div>
        <div className="metric-note">
          <span>
            {regressions} regression{regressions !== 1 && 's'}
          </span>
          <span className="dot-sep">·</span>
          <span>
            {report.candidate.passed_cases}/{report.candidate.total_cases} cases passed
          </span>
        </div>
        <svg className="shield" viewBox="0 0 130 150" fill="none" aria-hidden>
          {[1.4, 1.16, 0.92, 0.68, 0.44].map((scale, i) => (
            <path
              key={scale}
              transform={`translate(65 75) scale(${scale}) translate(-65 -75)`}
              d="M65 6 122 27v42c0 36-30 61-57 75C38 130 8 105 8 69V27Z"
              stroke="currentColor"
              strokeWidth={1.5 / scale}
              fill="currentColor"
              fillOpacity={0.04 + i / 80}
            />
          ))}
        </svg>
      </article>
      <article
        className="metric panel reliability"
        title="Mean case reliability. Changes are in percentage points."
      >
        <h3>
          Reliability <span className="subtle">({reliabilityLabel(report)})</span>
        </h3>
        <div className="metric-body">
          <div className="metric-value">{number(rate)}%</div>
          <svg className="ring" viewBox="0 0 44 44" aria-hidden>
            <circle cx="22" cy="22" r="18" />
            <circle cx="22" cy="22" r="18" pathLength="100" strokeDasharray={rate + ' 100'} />
          </svg>
        </div>
        <div className="metric-note">
          <span className={diff < 0 ? 'negative' : diff > 0 ? 'positive' : ''}>
            <Trend size={16} />
            {delta(diff)} pp
          </span>
          vs baseline
        </div>
      </article>
      <Budget kind="latency" before={before} current={current} />
      <Budget kind="tokens" before={before} current={current} />
    </section>
  )
}
