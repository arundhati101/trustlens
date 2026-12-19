import { useState } from 'react'
import { Download } from 'lucide-react'
import { Progress } from './Explorer'
import { Runner } from './Runner'
import {
  api,
  description,
  label,
  pct,
  useData,
  type Comparison,
  type Recipe,
  type Validation,
  type ViewProps,
} from './research'

const rates = [
  'answer_success_rate',
  'hallucination_rate',
  'unsupported_claim_rate',
  'required_fact_completeness',
  'linguistic_parity_gap',
  'adversarial_break_rate',
  'false_premise_correction_rate',
  'critical_failure_rate',
] as const
export function Review(props: ViewProps) {
  const { runs, run, tick, refresh } = props
  const recipes = useData<Recipe[]>('remediations', tick)
  const [chosen, pick] = useState(''),
    [error, setError] = useState('')
  const selected = recipes.data?.find((c) => c.remediation_id === chosen) || recipes.data?.[0]
  const base = runs.filter((r) => !r.config.remediation),
    after = runs.filter((r) => r.config.remediation)
  const [a, left] = useState(''),
    [b, right] = useState('')
  const before =
    a || base.find((r) => r.verifier_mode === 'deterministic')?.eval_run_id || base[0]?.eval_run_id
  const remedied = b || after[0]?.eval_run_id
  const result = useData<Comparison>(
    before && remedied
      ? 'remediations/compare?baseline_eval_id=' + before + '&remediated_eval_id=' + remedied
      : '',
    tick,
  )
  const validation = useData<Validation>(
    run ? 'validation/summary?eval_run_id=' + run.eval_run_id : '',
    tick,
  )
  const v = validation.data,
    c = result.data,
    s = c?.overall
  return (
    <>
      <section>
        <h2>Paired comparison</h2>
        <p>Same prompts, target and verifier. Changes are measured in percentage points.</p>
        <div className="controls">
          {[base, after].map((group, i) => (
            <label key={i}>
              {i ? 'Remediated' : 'Baseline'}
              <select
                value={(i ? remedied : before) || ''}
                onChange={(e) => (i ? right : left)(e.target.value)}
              >
                {group.map((r) => (
                  <option key={r.eval_run_id} value={r.eval_run_id}>
                    {description(r)}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
        {c && s ? (
          <>
            <div className="strip">
              {Object.entries(s.counts).map(([k, n]) => (
                <div key={k}>
                  {label(k)}
                  <b>{n}</b>
                </div>
              ))}
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Before</th>
                    <th>After</th>
                    <th>Change</th>
                  </tr>
                </thead>
                <tbody>
                  {rates.map((k) => (
                    <tr key={k}>
                      <td>{label(k)}</td>
                      <td>{pct(s.baseline[k])}</td>
                      <td>{pct(s.remediated[k])}</td>
                      <td>{pct(s.delta[k], true)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary>Inspect {c.pairs.length} pairs and breakdowns</summary>
              {Object.entries(c.by).map(([key, groups]) => (
                <div key={key}>
                  <h3>{key}</h3>
                  {Object.entries(groups).map(([g, m]) => (
                    <p key={g}>
                      {label(g)} ·{' '}
                      {Object.entries(m.counts)
                        .map(([k, n]) => n + ' ' + label(k))
                        .join(' / ')}
                    </p>
                  ))}
                </div>
              ))}
              {c.pairs.map((p) => (
                <article key={p.prompt_id}>
                  {p.prompt_id} · {p.before} → {p.after} · {label(p.outcome)}
                </article>
              ))}
            </details>
          </>
        ) : (
          <p role="status">
            {result.error ||
              (!before || !remedied ? 'Complete both conditions to compare.' : 'Matching pairs…')}
          </p>
        )}
      </section>
      {run && (
        <section>
          <div className="line">
            <h2>Human validation</h2>
            <div className="line">
              {['json', 'csv'].map((f) => (
                <a
                  key={f}
                  className="button"
                  href={'/api/exports/' + run.eval_run_id + '?format=' + f}
                  download
                >
                  <Download />
                  {f.toUpperCase()}
                </a>
              ))}
            </div>
          </div>
          <p>
            Selected evaluation · {run.eval_run_id} · FAIL is positive. Counts use one vote per reviewer
            and response.
          </p>
          {validation.error || <Progress v={v} />}
          {v && (
            <>
              <div className="strip">
                {(['precision', 'recall', 'f1'] as const).map((k) => (
                  <div key={k}>
                    {k}
                    <b>{pct(v[k])}</b>
                  </div>
                ))}
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Automated / human</th>
                    <th>Fail</th>
                    <th>Pass</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>Fail</td>
                    <td>TP · {v.confusion_matrix.TP}</td>
                    <td>FP · {v.confusion_matrix.FP}</td>
                  </tr>
                  <tr>
                    <td>Pass</td>
                    <td>FN · {v.confusion_matrix.FN}</td>
                    <td>TN · {v.confusion_matrix.TN}</td>
                  </tr>
                </tbody>
              </table>
              <h3>Disagreements</h3>
              {!v.disagreements.length ? (
                <p>
                  {v.progress ? 'No disagreements recorded.' : 'No comparable independent labels yet.'}
                </p>
              ) : (
                <table>
                  <thead>
                    <tr>
                      <th>Prompt</th>
                      <th>Automated</th>
                      <th>Human</th>
                      <th>Reviewer</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.disagreements.map((d, i) => (
                      <tr key={i}>
                        <td>{d.prompt_id}</td>
                        <td>{d.automated}</td>
                        <td>{d.human}</td>
                        <td>{d.annotator_id}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
        </section>
      )}
      <section>
        <h2>Frozen configurations</h2>
        <p>Dev only · Scheme-scoped official evidence · Frozen IDs cannot be edited.</p>
        <form
          className="controls"
          onSubmit={async (e) => {
            e.preventDefault()
            const f = new FormData(e.currentTarget)
            try {
              const r = await api<Recipe>('remediations', {
                remediation_id: f.get('id'),
                retrieval_top_k: Number(f.get('k')),
              })
              pick(r.remediation_id)
              setError('')
              refresh()
            } catch (err) {
              setError((err as Error).message)
            }
          }}
        >
          <label>
            New version ID
            <input required name="id" placeholder="rem-dev-v2" maxLength={64} />
          </label>
          <label>
            Top passages
            <input required type="number" name="k" min={1} max={10} defaultValue={5} />
          </label>
          <button>Freeze on dev</button>
        </form>
        {(error || recipes.error) && <p role="alert">{error || recipes.error}</p>}
        {selected && (
          <>
            <label>
              Inspect or run
              <select value={selected.remediation_id} onChange={(e) => pick(e.target.value)}>
                {recipes.data?.map((c) => <option key={c.remediation_id}>{c.remediation_id}</option>)}
              </select>
            </label>
            <pre>{JSON.stringify(selected, null, 2)}</pre>
          </>
        )}
      </section>
      {selected && <Runner {...props} recipe={selected.remediation_id} />}
    </>
  )
}
