import { useEffect, useState } from 'react'
import {
  CircleCheck,
  CircleHelp,
  History as Clock,
  LayoutDashboard,
  LoaderCircle,
  Moon,
  RefreshCw,
  Sun,
  Unplug,
} from 'lucide-react'
import { catalog, errorMessage } from './api'
import type { Suite } from './contracts'
import { runPath, short } from './format'
import { Modal } from './components/Modal'
import { History } from './pages/History'
import { Diff } from './pages/Diff'

function route() {
  return window.location.pathname + window.location.search
}

function readTheme() {
  try {
    return localStorage.getItem('promptguard-theme') === 'dark'
  } catch {
    return false
  }
}

export default function App() {
  const [path, setPath] = useState(route)
  const [dark, setDark] = useState(readTheme)
  const [help, setHelp] = useState(false)
  const [pairs, setPairs] = useState<Suite[]>()
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const [lastDiff, setLastDiff] = useState('/')
  const [savedId, setSavedId] = useState('')
  const historyView = path === '/history'

  useEffect(() => {
    const back = () => setPath(route())
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    try {
      localStorage.setItem('promptguard-theme', dark ? 'dark' : 'light')
    } catch {
      /* Theme still applies when storage is disabled. */
    }
  }, [dark])

  useEffect(() => {
    const controller = new AbortController()
    setError('')
    catalog(controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) setPairs(items)
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(errorMessage(reason))
      })
    return () => controller.abort()
  }, [reload])

  function go(next: string) {
    if (next === path) return
    history.pushState(null, '', next)
    setPath(next)
  }
  function choose(pair: Suite, baseline = pair.baseline.run_id) {
    go(runPath(pair) + (baseline === pair.baseline.run_id ? '' : '?baseline_id=' + baseline))
  }
  function refreshAfterReplay(id: string) {
    setSavedId(id)
    setPairs(undefined)
    setReload((n) => n + 1)
    go('/diff/' + id)
  }
  const url = new URL(path, location.origin)
  const pair =
    path === '/'
      ? (pairs?.find((p) => p.slug === 'support') ?? pairs?.[0])
      : pairs?.find((p) => runPath(p) === url.pathname)
  const baseline = url.searchParams.get('baseline_id') ?? pair?.baseline.run_id
  const valid =
    pair &&
    pairs?.some(
      (p) => p.baseline.run_id === baseline && p.slug === pair.slug && p.revision === pair.revision,
    )

  useEffect(() => {
    if (!savedId || !pairs) return
    const timeout = window.setTimeout(() => setSavedId(''), 4000)
    return () => window.clearTimeout(timeout)
  }, [savedId, pairs])

  useEffect(() => {
    if (!valid || !pair) return
    const fixed = path === '/' ? runPath(pair) : path
    if (path === '/') {
      history.replaceState(null, '', fixed)
      setPath(fixed)
    }
    setLastDiff(fixed)
  }, [valid, path, pair])

  return (
    <>
      <header className="mast">
        <div className="wrap mast-inner">
          <a className="wordmark" href="/">
            <img alt="" src="/shield.svg" />
            PromptGuard
          </a>
          <nav>
            <button aria-current={!historyView ? 'page' : undefined} onClick={() => go(lastDiff)}>
              <LayoutDashboard />
              Dashboard
            </button>
            <button aria-current={historyView ? 'page' : undefined} onClick={() => go('/history')}>
              <Clock />
              Run history
            </button>
          </nav>
          <div className="utilities">
            <span className={'connection ' + (error ? 'offline' : !pairs ? 'pending' : '')}>
              <i />
              {error ? 'API offline' : pairs ? 'API connected' : 'Connecting'}
            </span>
            <button
              className="icon"
              aria-label={dark ? 'Use light theme' : 'Use dark theme'}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button className="icon" aria-label="Dashboard guide" onClick={() => setHelp(true)}>
              <CircleHelp />
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        {error ? (
          <section className="state" role="alert">
            <Unplug />
            <h2>Could not load runs</h2>
            <p>{error}</p>
            <button className="secondary" onClick={() => setReload((n) => n + 1)}>
              <RefreshCw />
              Retry
            </button>
          </section>
        ) : !pairs ? (
          <div className="state" role="status">
            <LoaderCircle className="spin" />
            Loading saved runs…
          </div>
        ) : !pairs.length ? (
          <div className="state">
            <h2>No saved comparisons</h2>
            <p>Start the API to initialize the replay suites, then refresh this view.</p>
            <button className="secondary" onClick={() => setReload((n) => n + 1)}>
              Refresh
            </button>
          </div>
        ) : historyView ? (
          <History pairs={pairs} choose={choose} />
        ) : pair && baseline && valid ? (
          <Diff
            pairs={pairs}
            pair={pair}
            baseline={baseline}
            choose={choose}
            replayed={refreshAfterReplay}
          />
        ) : (
          <div className="state">
            <h2>Comparison not found</h2>
            <p>Choose a saved run to open its diff.</p>
            <button className="secondary" onClick={() => go('/history')}>
              Open run history
            </button>
          </div>
        )}
      </main>
      {savedId && pair?.candidate.run_id === savedId && (
        <div role="status" className="toast">
          <CircleCheck size={18} />
          Replay saved <code>{short(savedId)}</code>
        </div>
      )}
      {help && (
        <Modal title="Reading a comparison" close={() => setHelp(false)}>
          <div className="guide-body">
            <h3>Gate status</h3>
            <p>
              A regression or policy failure blocks the gate. Select a case to inspect its checks and
              compare individual attempts.
            </p>
            <h3>Reliability</h3>
            <p>
              Pass@k is the chance that at least one of k attempts passes when drawn without replacement.
              The dashboard shows the mean across cases. Deltas are in percentage points (pp).
            </p>
            <h3>Checks</h3>
            <p>
              Tier 1 checks structured output, tools, patterns and budgets. A failure skips the Tier 2
              rubric. “Disabled” means no rubric was configured.
            </p>
            <h3>Replay</h3>
            <p>
              Run Replay compares recorded v2 against v1 without model keys. The arrow menu also offers a
              v1 control. Each replay saves a new comparison.
            </p>
          </div>
        </Modal>
      )}
    </>
  )
}
