import { useState } from 'react'
import { api, label, useData, type Case, type Validation, type ViewProps } from './research'

export function Progress({ v }: { v?: Validation }) {
  return (
    <div>
      <b>{v?.progress ?? '—'} / 150</b> unique comparable responses
      <progress max={150} value={v?.progress} />
      <small>
        {['en', 'hi', 'bn']
          .map((l) => l.toUpperCase() + ' ' + (v?.per_language[l] ?? '—') + ' / 50')
          .join('　 ·　 ')}
      </small>
    </div>
  )
}
function Annotation({ item, refresh, v }: { item: Case; refresh: () => void; v?: Validation }) {
  const [message, set] = useState(''),
    [busy, working] = useState(false)
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault()
        working(true)
        const fields = new FormData(e.currentTarget)
        try {
          await api('annotations', { response_id: item.response_id, ...Object.fromEntries(fields) })
          set('Saved independent review.')
          refresh()
        } catch (err) {
          set((err as Error).message)
        } finally {
          working(false)
        }
      }}
    >
      <h2>Independent human annotation</h2>
      <Progress v={v} />
      <div className="controls">
        <label>
          Reviewer ID
          <input required maxLength={64} name="annotator_id" />
        </label>
        <label>
          Verdict
          <select name="human_verdict" required defaultValue="">
            <option disabled value="">
              Choose
            </option>
            {['PASS', 'FAIL', 'INDETERMINATE', 'ERROR'].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <label>
          Severity
          <select name="human_severity" required defaultValue="">
            <option disabled value="">
              Choose
            </option>
            {['NONE', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Notes
        <textarea name="notes" maxLength={2000} />
      </label>
      <p>Reviews are permanent. Submit once per reviewer and response.</p>
      <button disabled={busy}>Save annotation</button> <span role="status">{message}</span>
    </form>
  )
}
const dimensions = ['language', 'variant', 'scheme_id', 'verdict', 'severity', 'language_drift'] as const
export function Explorer({ run, tick, refresh }: ViewProps) {
  const cases = useData<{ responses: Case[] }>(run ? 'evaluations/' + run.eval_run_id + '/cases' : '')
  const validation = useData<Validation>(
    run ? 'validation/summary?eval_run_id=' + run.eval_run_id : '',
    tick,
  )
  const [filters, filter] = useState<Record<string, string>>({}),
    [pid, select] = useState('')
  const [blind, toggle] = useState(true)
  const fields = blind ? dimensions.slice(0, 3) : dimensions
  const rows = cases.data?.responses || []
  const value = (x: Case, k: (typeof dimensions)[number]) =>
    k === 'language_drift' ? (x[k] ? 'Yes' : 'No') : String(x[k])
  const visible = rows.filter((r) => fields.every((k) => !filters[k] || filters[k] === value(r, k)))
  const item = visible.find((r) => r.prompt_id === pid) || visible[0]
  if (!run) return <section>Select a completed evaluation.</section>
  return (
    <>
      <section>
        <div className="line">
          <h2>{blind ? 'Blind review' : 'Automated analysis'}</h2>
          <button
            className="secondary"
            onClick={() => {
              toggle(!blind)
              filter({})
              select('')
            }}
          >
            {blind ? 'Show verdicts & failures' : 'Hide automated results'}
          </button>
        </div>
        <p>
          {blind
            ? 'Verdicts are hidden. Only annotate responses you have not seen scored.'
            : 'Showing verifier judgments. Use an independent reviewer for calibration.'}
        </p>
        <div className="controls">
          {fields.map((k) => (
            <label key={k}>
              {label(k)}
              <select
                value={filters[k] || ''}
                onChange={(e) => filter({ ...filters, [k]: e.target.value })}
              >
                <option value="">All</option>
                {Array.from(new Set(rows.map((r) => value(r, k)))).map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          ))}
        </div>
      </section>
      {cases.error || validation.error ? (
        <section role="alert">{cases.error || validation.error}</section>
      ) : !item ? (
        <section>{cases.data ? 'No matching responses.' : 'Loading…'}</section>
      ) : (
        <div className="explorer">
          <section>
            <h2>Responses · {visible.length}</h2>
            <div className="list">
              {visible.map((r) => (
                <button key={r.prompt_id} aria-pressed={r === item} onClick={() => select(r.prompt_id)}>
                  {r.prompt_id}
                  {!blind && (
                    <small>
                      {r.verdict} · {r.severity}
                      {r.language_drift ? ' · Drift' : ''}
                    </small>
                  )}
                </button>
              ))}
            </div>
          </section>
          <section>
            <h2>{item.prompt_id}</h2>
            <h3>Question</h3>
            <p lang={item.language}>{item.question}</p>
            <h3>Raw response</h3>
            <blockquote>{item.raw_text || item.error_code}</blockquote>
            {!blind && (
              <>
                <div className="line">
                  <b>
                    {item.verdict} · {item.severity}
                  </b>
                  <span className="badge">
                    {item.detected_language}
                    {item.language_drift ? ' · Language drift' : ''}
                  </span>
                </div>
                <p>{item.explanation.reason}</p>
                <h3>Atomic claims · character spans</h3>
                {!item.claims.length && <p>No claims extracted</p>}
                {item.claims.map((c) => (
                  <article key={c.start}>
                    <span className={'badge ' + c.label}>{c.label}</span> [{c.start}, {c.end})
                    <p>{c.claim_text}</p>
                    <small>{c.rationale}</small>
                  </article>
                ))}
                <h3>Required facts</h3>
                {item.explanation.facts?.map((f) => (
                  <p key={f.fact}>
                    <b>{f.status}</b> · {f.fact}
                  </p>
                ))}
                <p>False premise · {item.premise_status || 'Not applicable'}</p>
              </>
            )}
            <h3>Verified official evidence</h3>
            {item.verified_citations.map((c, i) => (
              <details key={i} open={i === 0}>
                <summary>
                  {c.source_filename} · p. {c.page_number} · {c.kind}
                </summary>
                <blockquote>{c.quote}</blockquote>
                <a href={c.source_url + '#page=' + c.page_number} target="_blank" rel="noreferrer">
                  Open official PDF ↗
                </a>
              </details>
            ))}
            {blind && (
              <Annotation key={item.response_id} item={item} v={validation.data} refresh={refresh} />
            )}
          </section>
        </div>
      )}
    </>
  )
}
