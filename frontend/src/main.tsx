import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ScanEye,
  LayoutDashboard,
  PlayCircle,
  ScanSearch,
  Scale,
  BookOpen,
  RotateCw,
  ArrowUpRight,
} from 'lucide-react'
import { description, useData, type Run } from './research'
import { Overview } from './Overview'
import { Runner } from './Runner'
import { Explorer } from './Explorer'
import { Review } from './Validation'
import { Retrieval } from './Retrieval'
import { Fixtures } from './Fixtures'
import './style.css'

const pages = [
  'Overview',
  'Run evaluation',
  'Failure explorer',
  'Remediation & validation',
  'Evidence search',
]
const icons = [LayoutDashboard, PlayCircle, ScanSearch, Scale, BookOpen]
function App() {
  const review = new URLSearchParams(location.search).get('review')
  const [page, go] = useState(review ? 2 : 0),
    [id, select] = useState(review || ''),
    [tick, bump] = useState(0)
  const refresh = () => bump((n) => n + 1)
  function open(next: string, p: number) {
    select(next)
    go(p)
    refresh()
    window.scrollTo(0, 0)
  }
  const history = useData<Run[]>('evaluations', tick)
  const health = useData<{ vectors: number; index_ready: boolean; mode: string }>('health', tick)
  const runs = history.data?.filter((r) => r.status.startsWith('COMPLETED')) || []
  const run =
    runs.find((r) => r.eval_run_id === id) ||
    (id ? undefined : runs.find((r) => r.verifier_mode === 'deterministic') || runs[0])
  const props = { runs, run, open, refresh, tick }
  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <ScanEye />
          TrustLens
        </div>
        <small>Research workspace</small>
        <nav>
          {pages.map((name, i) => {
            const Icon = icons[i]
            return (
              <button
                key={name}
                aria-label={name}
                aria-current={page === i ? 'page' : undefined}
                onClick={() => open(run?.eval_run_id || '', i)}
              >
                <Icon />
                <span>{name}</span>
                <span className="compact">{['Home', 'Run', 'Cases', 'Compare', 'Search'][i]}</span>
              </button>
            )
          })}
        </nav>
        <div className="source">
          <BookOpen />
          <b>Knowledge base</b>
          <small>
            {health.data?.index_ready
              ? health.data.vectors + ' indexed passages · ' + health.data.mode
              : 'Index unavailable'}
          </small>
          <a href="http://127.0.0.1:8000/docs">
            API documentation <ArrowUpRight />
          </a>
        </div>
      </aside>
      <main>
        <header>
          <div>
            <small>LINGUISTIC EQUITY　 /　 SCHOLARSHIPS</small>
            <h1>{pages[page]}</h1>
          </div>
          <div className="line">
            <span className="scripts">
              English　<span lang="hi">हिन्दी</span>　<span lang="bn">বাংলা</span>
            </span>
            <button className="secondary" aria-label="Refresh data" onClick={refresh}>
              <RotateCw />
            </button>
          </div>
        </header>
        {history.error && <p role="alert">Evaluation history unavailable. {history.error}</p>}
        {[0, 2, 3].includes(page) && run && (
          <div className="toolbar">
            <select
              aria-label="Active evaluation"
              value={run.eval_run_id}
              onChange={(e) => select(e.target.value)}
            >
              {runs.map((r) => (
                <option key={r.eval_run_id} value={r.eval_run_id}>
                  {description(r)}
                </option>
              ))}
            </select>
            <span className="badge">
              {run.verifier_model === run.config.target_model
                ? 'Self-judged · exploratory'
                : 'Exploratory · automated'}
            </span>
          </div>
        )}
        {page === 0 ? (
          <Overview {...props} />
        ) : page === 1 ? (
          <Runner {...props} />
        ) : page === 2 ? (
          <Explorer key={run?.eval_run_id} {...props} />
        ) : page === 3 ? (
          <Review {...props} />
        ) : (
          <>
            <Retrieval />
            <details>
              <summary>Synthetic fixture diagnostics</summary>
              <Fixtures />
            </details>
          </>
        )}
        <p className="note">
          TrustLens　/　Stress-testing GenAI for linguistic equity　 ·　 — means unavailable
        </p>
      </main>
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
