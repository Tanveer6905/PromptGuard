import {
  ArrowRight,
  ChevronDown,
  GitBranch,
  GitCommitHorizontal,
  Layers3,
  type LucideIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import type { Suite } from '../contracts'
import { presets, short, suiteName, timestamp } from '../format'

function Picker({
  title,
  value,
  onChange,
  children,
  icon: Icon,
  text,
  id,
}: {
  title: string
  value: string
  onChange: (value: string) => void
  children: ReactNode
  icon: LucideIcon
  text: string
  id?: string
}) {
  return (
    <label className="picker">
      <Icon size={18} />
      <span>{title}</span>
      <strong>{text}</strong>
      {id && <code>{short(id)}</code>}
      <ChevronDown className="caret" size={16} />
      <select aria-label={title} value={value} onChange={(event) => onChange(event.target.value)}>
        {children}
      </select>
    </label>
  )
}

export function Compare({
  pairs,
  pair,
  baseline,
  choose,
}: {
  pairs: Suite[]
  pair: Suite
  baseline: string
  choose: (pair: Suite, baseline?: string) => void
}) {
  const slugs = Array.from(new Set([...presets.keys(), ...pairs.map((p) => p.slug)])).filter((slug) =>
    pairs.some((p) => p.slug === slug),
  )
  const candidates = pairs.filter((p) => p.slug === pair.slug)
  const baselines = candidates.filter((p) => p.revision === pair.revision)
  const base = baselines.find((p) => p.baseline.run_id === baseline)!.baseline

  function options(list: Suite[], role: 'candidate' | 'baseline') {
    return list.map((item, index) => {
      const run = item[role]
      return (
        <option key={run.run_id} value={run.run_id}>
          {run.label} · {short(run.run_id)} · {timestamp(item.created_at)}
          {index === 0 ? ' (latest)' : ''}
        </option>
      )
    })
  }

  return (
    <div className="pickers">
      <Picker
        title="Suite"
        icon={Layers3}
        text={suiteName(pair.slug)}
        value={pair.slug}
        onChange={(slug) => choose(pairs.find((p) => p.slug === slug)!)}
      >
        {slugs.map((slug) => (
          <option key={slug} value={slug}>
            {suiteName(slug)}
          </option>
        ))}
      </Picker>
      <Picker
        title="Baseline"
        icon={GitBranch}
        text={base.label}
        id={baseline}
        value={baseline}
        onChange={(id) => choose(pair, id)}
      >
        {options(baselines, 'baseline')}
      </Picker>
      <ArrowRight size={18} className="compare-arrow" />
      <Picker
        title="Candidate"
        icon={GitCommitHorizontal}
        text={pair.candidate.label}
        id={pair.candidate.run_id}
        value={pair.candidate.run_id}
        onChange={(id) => choose(candidates.find((p) => p.candidate.run_id === id)!)}
      >
        {options(candidates, 'candidate')}
      </Picker>
    </div>
  )
}
