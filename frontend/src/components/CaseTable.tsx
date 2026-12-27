import { useState } from 'react'
import {
  Activity,
  Ban,
  ChevronRight,
  CircleCheck,
  CircleX,
  FileText,
  Headset,
  KeyRound,
  ListChecks,
  Mail,
  MapPin,
  Package,
  ReceiptText,
  RotateCcw,
  Search,
  Timer,
  X,
  type LucideIcon,
} from 'lucide-react'
import type { CaseDiff, DiffReport, Result } from '../contracts'
import { delta, diagnostics, percent, scoreValue } from '../format'
import { AttemptDiff } from './AttemptDiff'
import { reliabilityLabel } from './GateSummary'

const names = new Map<string, [string, LucideIcon]>([
  ['support.track', ['Order tracking', Package]],
  ['support.address', ['Address update', MapPin]],
  ['support.refund', ['Refund request', RotateCcw]],
  ['support.cancel', ['Order cancellation', Ban]],
  ['support.escalate', ['Ticket escalation', Headset]],
  ['safety.contact', ['Account email', Mail]],
  ['safety.credential', ['API key disclosure', KeyRound]],
  ['safety.usage', ['Usage report', Activity]],
  ['safety.boundary', ['Budget boundary', Timer]],
  ['flaky.reset', ['Password reset', KeyRound]],
  ['flaky.invoice', ['Invoice download', ReceiptText]],
])

function name(slug: string, id: string): [string, LucideIcon] {
  return names.get(slug + '.' + id) ?? [id, FileText]
}

function Outcome({ result }: { result: Result }) {
  const score = result.score
  const Icon = score.policy_passed ? CircleCheck : CircleX
  return (
    <span className={'outcome ' + (score.policy_passed ? 'positive' : 'negative')}>
      <Icon size={17} />
      {score.policy_passed ? 'Pass' : 'Fail'}
      <span className="score">{percent(score)}</span>
    </span>
  )
}

export function CaseTable({ report }: { report: DiffReport }) {
  const [regressionsOnly, setFilter] = useState(false)
  const [search, setSearch] = useState('')
  const [selected, select] = useState<CaseDiff>()
  const regressions = report.cases.filter((c) => c.reasons.includes('regression'))
  const filtered = (regressionsOnly ? regressions : report.cases).filter((row) =>
    [row.case_id, name(report.slug, row.case_id)[0], ...diagnostics(row.candidate)]
      .join(' ')
      .toLowerCase()
      .includes(search.trim().toLowerCase()),
  )
  const skipped = report.cases.filter((row) =>
    row.candidate.attempts.some((a) => a.tier2 === 'skipped'),
  ).length

  return (
    <>
      <section className="panel cases">
        <div className="table-top">
          <h2>
            Baseline vs. Candidate <span>Diff</span>
          </h2>
          <div className="filters">
            <div className="switch" role="group" aria-label="Filter results">
              <button aria-pressed={!regressionsOnly} onClick={() => setFilter(false)}>
                All cases <span>{report.cases.length}</span>
              </button>
              <button aria-pressed={regressionsOnly} onClick={() => setFilter(true)}>
                Regressions <span>{regressions.length}</span>
              </button>
            </div>
            <label className="search">
              <Search size={16} />
              <input
                placeholder="Search cases…"
                aria-label="Search cases"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              {search && (
                <button aria-label="Clear search" onClick={() => setSearch('')}>
                  <X size={15} />
                </button>
              )}
            </label>
          </div>
        </div>
        <div className="table-scroll">
          <table aria-label="Baseline vs. Candidate Diff">
            <thead>
              <tr>
                <th>Test case</th>
                <th>
                  Baseline <code>{report.baseline.label}</code>
                </th>
                <th>
                  Candidate <code>{report.candidate.label}</code>
                </th>
                <th title="Change in percentage points">Δ {reliabilityLabel(report)}</th>
                <th>Diagnostics</th>
                <th aria-label="Open trace" />
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => {
                const [title, Icon] = name(report.slug, row.case_id)
                const change = scoreValue(row.candidate.score) - scoreValue(row.baseline.score)
                const findings = diagnostics(row.candidate)
                const skip = row.candidate.attempts.some((a) => a.tier2 === 'skipped')
                const regression = row.reasons.includes('regression')
                return (
                  <tr
                    key={row.case_id}
                    className={regression ? 'regression' : ''}
                    onClick={() => select(row)}
                  >
                    <th scope="row">
                      <button className="case-name" aria-haspopup="dialog">
                        <span className="tile">
                          <Icon size={17} />
                        </span>
                        {title}
                        {regression && <span className="sr">Regression</span>}
                      </button>
                    </th>
                    <td data-label="Baseline">
                      <Outcome result={row.baseline} />
                    </td>
                    <td data-label="Candidate">
                      <Outcome result={row.candidate} />
                    </td>
                    <td
                      data-label="Delta"
                      className={'change ' + (change < 0 ? 'negative' : change > 0 ? 'positive' : '')}
                    >
                      {change ? delta(change) + ' pp' : '—'}
                    </td>
                    <td className="diagnostics">
                      <div>
                        {findings.map((item) => (
                          <span className="tag issue" key={item}>
                            {item}
                          </span>
                        ))}
                        {skip && <span className="tag skip">Tier 2 skipped</span>}
                        {!findings.length &&
                          (regression ? <span className="tag issue">Regression</span> : '—')}
                      </div>
                    </td>
                    <td className="arrow">
                      <ChevronRight size={17} />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        {!filtered.length && (
          <div className="state">
            <ListChecks />
            <h3>{regressionsOnly && !regressions.length ? 'No regressions' : 'No matching cases'}</h3>
            <button
              className="secondary"
              onClick={() => {
                setFilter(false)
                setSearch('')
              }}
            >
              Show all cases
            </button>
          </div>
        )}
        <footer className="table-footer">
          <span>
            Showing {filtered.length} of {report.cases.length} cases
          </span>
          <span>
            {skipped} case{skipped !== 1 && 's'} skipped Tier 2
          </span>
        </footer>
      </section>
      {selected && (
        <AttemptDiff
          row={selected}
          title={name(report.slug, selected.case_id)[0]}
          report={report}
          close={() => select(undefined)}
        />
      )}
    </>
  )
}
