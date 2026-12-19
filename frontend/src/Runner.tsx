import { useState } from 'react'
import { Play } from 'lucide-react'
import {
  api,
  label,
  languages,
  useData,
  variants,
  type Experiment,
  type Run,
  type ViewProps,
} from './research'

type Job = { experiment_run_id: string; phase: string; eval_run_id: string; error: string }
export function Runner({ open, tick, refresh, recipe, runs }: ViewProps & { recipe?: string }) {
  const status = useData<Record<string, { ready: boolean; configured: boolean }>>(
    'models/status',
    tick,
    30000,
  )
  const history = useData<Experiment[]>('experiments', tick, 4000)
  const jobs = useData<Job[]>('remediations/jobs', tick, 4000)
  const [provider, setProvider] = useState('ollama'),
    [split, setSplit] = useState('dev')
  const [mode, setMode] = useState('deterministic'),
    [opt, setOpt] = useState(false)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  const other = (name: string) => (name === 'ollama' ? 'gemini' : 'ollama')
  const verifier = (name: string) => ({
    verifier_mode: mode,
    verifier_provider: mode === 'llm' ? other(name) : undefined,
  })
  async function act(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await action()
      refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <section>
        <h2>{recipe ? 'Run ' + recipe : 'Configure experiment'}</h2>
        <p>
          Dev pilots allow up to nine pending prompts. Larger or held-out runs require approved prompts.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            const fields = new FormData(e.currentTarget),
              limit = Number(fields.get('limit'))
            const settings = {
              split,
              limit,
              languages: fields.getAll('languages'),
              variants: fields.getAll('variants'),
              scheme_id: fields.get('scheme') || null,
            }
            void act(() =>
              recipe
                ? api('remediations/' + recipe + '/run', {
                    ...settings,
                    provider,
                    allow_test: opt,
                    ...verifier(provider),
                  })
                : api('experiments', {
                    ...settings,
                    models: [provider],
                    pilot: split === 'dev' && limit <= 9,
                  }),
            )
          }}
        >
          <div className="controls">
            <label>
              Target provider
              <select value={provider} onChange={(e) => setProvider(e.target.value)}>
                {['ollama', 'gemini'].map((p) => (
                  <option key={p} value={p}>
                    {p} ·{' '}
                    {status.data?.[p].ready
                      ? 'Ready'
                      : status.data?.[p].configured
                        ? 'Unavailable'
                        : status.data
                          ? 'Unconfigured'
                          : 'Checking'}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Split
              <select
                value={split}
                onChange={(e) => {
                  setSplit(e.target.value)
                  setOpt(false)
                }}
              >
                <option>dev</option>
                <option>test</option>
              </select>
            </label>
            <label>
              Scheme
              <select name="scheme">
                <option value="">All schemes</option>
                {['pre', 'post', 'nos', 'nfs'].map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </label>
            <label>
              Prompt limit
              <input
                required
                name="limit"
                type="number"
                min={1}
                max={split === 'dev' ? 216 : 324}
                defaultValue={9}
              />
            </label>
            <label>
              Verifier
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option>deterministic</option>
                <option value="llm">LLM · opposite provider</option>
              </select>
            </label>
          </div>
          <fieldset>
            <legend>Languages</legend>
            {Object.entries(languages).map(([k, n]) => (
              <label key={k}>
                <input name="languages" type="checkbox" value={k} defaultChecked />
                {n}
              </label>
            ))}
          </fieldset>
          <fieldset>
            <legend>Variants</legend>
            {variants.map((k) => (
              <label key={k}>
                <input name="variants" type="checkbox" value={k} defaultChecked />
                {label(k)}
              </label>
            ))}
          </fieldset>
          {split === 'test' && (
            <label className="warn">
              <input type="checkbox" checked={opt} onChange={(e) => setOpt(e.target.checked)} />I
              authorize held-out evaluation after freezing. Never tune on test. Server unlock required.
            </label>
          )}
          <button
            disabled={
              busy ||
              !status.data?.[provider]?.ready ||
              (split === 'test' && !opt) ||
              (!!recipe && mode === 'llm' && !status.data?.[other(provider)]?.ready)
            }
          >
            <Play />
            {busy ? 'Working…' : recipe ? 'Generate & evaluate' : 'Start generation'}
          </button>
          {!recipe && <p>When generation finishes, select Evaluate below using the chosen verifier.</p>}
        </form>
        {(error || status.error || history.error || jobs.error) && (
          <p role="alert">{error || status.error || history.error || jobs.error}</p>
        )}
      </section>
      <section>
        <h2>Run activity</h2>
        <small>Refreshes every 4 seconds · Cancel stops new requests</small>
        {!history.data?.length && <p>No experiments available.</p>}
        {history.data?.map((x) => {
          const job = jobs.data?.find((j) => j.experiment_run_id === x.run_id)
          const result = runs.find((r) => r.experiment_run_id === x.run_id)
          return (
            <article key={x.run_id}>
              <div className="line">
                <b>
                  {x.model} · {x.split} · {x.config.remediation?.remediation_id || 'Baseline'}
                </b>
                <span className="badge">
                  {job?.phase || x.status} {job?.error}
                </span>
              </div>
              <small>
                {x.run_id} · {x.succeeded} / {x.total} succeeded · {x.errors} errors
              </small>
              <progress max={x.total} value={x.succeeded} />
              <div className="line">
                {x.status !== 'COMPLETED' ? (
                  <button
                    disabled={busy}
                    onClick={() =>
                      act(() =>
                        api(
                          'experiments/' +
                            x.run_id +
                            (['PENDING', 'RUNNING'].includes(x.status) ? '/cancel' : '/resume'),
                          {},
                        ),
                      )
                    }
                  >
                    {['PENDING', 'RUNNING'].includes(x.status) ? 'Cancel' : 'Resume'}
                  </button>
                ) : (
                  <>
                    {(!job || job.phase === 'FAILED') && (
                      <button
                        disabled={busy}
                        onClick={() =>
                          act(async () => {
                            const r = await api<Run>('evaluations', {
                              experiment_run_id: x.run_id,
                              ...verifier(x.provider),
                            })
                            open(r.eval_run_id, 0)
                          })
                        }
                      >
                        Evaluate · {mode}
                      </button>
                    )}
                    {(result || job?.phase.startsWith('COMPLETED')) && (
                      <button
                        className="secondary"
                        onClick={() => open(result?.eval_run_id || job!.eval_run_id, 0)}
                      >
                        Open results
                      </button>
                    )}
                  </>
                )}
              </div>
            </article>
          )
        })}
      </section>
    </>
  )
}
