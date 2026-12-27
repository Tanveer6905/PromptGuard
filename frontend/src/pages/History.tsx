import { useState } from 'react'
import { ArrowRight, ChevronRight, History as HistoryIcon } from 'lucide-react'
import { short, suiteName, timestamp } from '../format'
import type { Suite } from '../contracts'

export function History({ pairs, choose }: { pairs: Suite[]; choose: (pair: Suite) => void }) {
  const [slug, setSlug] = useState('')
  const items = pairs.filter((p) => !slug || p.slug === slug)
  return (
    <>
      <div className="page-heading">
        <h1>Run history</h1>
        <select
          className="select"
          aria-label="Filter suite"
          value={slug}
          onChange={(e) => setSlug(e.target.value)}
        >
          <option value="">All suites</option>
          {[...new Set(pairs.map((p) => p.slug))].map((key) => (
            <option key={key} value={key}>
              {suiteName(key)}
            </option>
          ))}
        </select>
      </div>
      <section className="panel history">
        {items.map((p) => (
          <button key={p.suite_id} onClick={() => choose(p)}>
            <span className="tile">
              <HistoryIcon size={18} />
            </span>
            <strong>{suiteName(p.slug)}</strong>
            <span className="history-pair">
              {p.baseline.label} <code>{short(p.baseline.run_id)}</code>
              <ArrowRight size={15} />
              {p.candidate.label} <code>{short(p.candidate.run_id)}</code>
            </span>
            <span>
              {p.candidate.passed_cases}/{p.candidate.total_cases} passed
            </span>
            <time dateTime={p.created_at}>{timestamp(p.created_at)}</time>
            <ChevronRight size={18} />
          </button>
        ))}
      </section>
    </>
  )
}
