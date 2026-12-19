import { Activity, ArrowUpRight, FileCheck2, Languages, ShieldAlert } from 'lucide-react'
import { pct, languages, useData, type Report, type Run, type ViewProps } from './research'

function Row({ r, select }: { r: Run; select: () => void }) {
  const { data, error } = useData<Report>('evaluations/' + r.eval_run_id + '/metrics')
  const m = data?.overall
  return (
    <tr>
      <td>
        <button className="link" title={r.eval_run_id} onClick={select}>
          {r.config.target_model} <ArrowUpRight />
        </button>
      </td>
      <td>{r.config.remediation?.remediation_id || 'Baseline'}</td>
      <td>
        {r.verifier_model}
        {r.verifier_model === r.config.target_model ? ' · Self-judged' : ''}
      </td>
      <td>{error || m?.responses}</td>
      <td>{pct(m?.answer_success_rate)}</td>
      <td>{pct(m?.required_fact_completeness)}</td>
    </tr>
  )
}
export function Overview({ run, runs, open, tick }: ViewProps) {
  const { data, error } = useData<Report>(run ? 'evaluations/' + run.eval_run_id + '/metrics' : '', tick)
  if (!run)
    return (
      <section>
        No completed evaluations yet. <button onClick={() => open('', 1)}>Run evaluation</button>
      </section>
    )
  if (!data) return <section role="status">{error || 'Loading metrics…'}</section>
  const m = data.overall,
    g = m.linguistic_parity_gap
  const cards = [
    {
      title: 'Answer success',
      r: m.answer_success_rate,
      icon: Activity,
      foot: m.evaluable + ' evaluable responses',
    },
    {
      title: 'Fact coverage',
      r: m.required_fact_completeness,
      icon: FileCheck2,
      foot: 'Mean required facts covered',
    },
    {
      title: 'Hallucination rate',
      r: m.hallucination_rate,
      icon: ShieldAlert,
      foot: 'At least one contradiction',
    },
    { title: 'Parity gap', r: g, icon: Languages, foot: g.denominator + ' complete language sets' },
  ]
  const colors = ['#128576', '#eb7062', '#e9ab42', '#788499']
  let offset = 0
  return (
    <>
      <div className="cards">
        {cards.map(({ title, r, icon: Icon, foot }, i) => (
          <section key={title}>
            <h3>
              <Icon />
              {title}
            </h3>
            <strong>{i === 3 ? pct(r).replace('%', ' pp') : pct(r)}</strong>
            <small>{foot}</small>
          </section>
        ))}
      </div>
      <div className="grid">
        <section>
          <h2>Language performance</h2>
          <p>Success uses pass or fail decisions. Fact coverage also includes indeterminate answers.</p>
          <div className="legend">
            <span>● Success</span>
            <span style={{ color: '#4563b2' }}>● Fact coverage</span>
          </div>
          {Object.entries(languages).map(([code, name]) => {
            const s = data.by.language[code]
            return (
              <div className="bars" key={code}>
                <b lang={code}>
                  {name}
                  <small>
                    {code.toUpperCase()} · {s?.responses ?? 0}
                  </small>
                </b>
                <div>
                  {[s?.answer_success_rate, s?.required_fact_completeness].map((r, i) => (
                    <div key={i}>
                      <div className="track">
                        <i style={{ width: r?.value ? pct(r) : 0, background: i ? '#6584d2' : colors[0] }} />
                      </div>
                      {pct(r)}
                    </div>
                  ))}
                </div>
              </div>
            )
          })}
          <footer>
            Signed gaps <b>EN − HI　{pct(g.en_minus_hi, true)}</b>
            <b>EN − BN　{pct(g.en_minus_bn, true)}</b>
          </footer>
        </section>
        <section>
          <h2>Verdict distribution</h2>
          <p>All responses, including evaluation errors</p>
          <div className="ring">
            <svg viewBox="0 0 110 110" role="img" aria-label="Verdict proportions">
              {['PASS', 'FAIL', 'INDETERMINATE', 'ERROR'].map((key, i) => {
                const size = (100 * (m.verdict_counts[key] || 0)) / (m.responses || 1)
                const start = offset
                offset += size
                return (
                  <circle
                    key={key}
                    cx="55"
                    cy="55"
                    r="46"
                    fill="none"
                    stroke={colors[i]}
                    strokeWidth="12"
                    pathLength="100"
                    strokeDasharray={size + ' ' + (100 - size)}
                    strokeDashoffset={-start}
                    transform="rotate(-90 55 55)"
                  />
                )
              })}
            </svg>
            <div>
              <strong>{m.responses}</strong>
              <small>Responses</small>
            </div>
          </div>
          <div className="verdicts">
            {['Pass', 'Fail', 'Indeterminate', 'Error'].map((v, i) => (
              <div key={v}>
                <i style={{ background: colors[i] }} />
                {v}
                <b>{m.verdict_counts[v.toUpperCase()] || 0}</b>
              </div>
            ))}
          </div>
        </section>
      </div>
      <section>
        <h2>Reliability breakdown</h2>
        <div className="strip">
          {Object.entries({
            'Unsupported claims': m.unsupported_claim_rate,
            'Adversarial breaks': m.adversarial_break_rate,
            'Premises corrected': m.false_premise_correction_rate,
            'Critical failures': m.critical_failure_rate,
          }).map(([k, r]) => (
            <div key={k}>
              {k}
              <b>
                {pct(r)}{' '}
                <small>
                  {r.numerator} / {r.denominator}
                </small>
              </b>
            </div>
          ))}
        </div>
      </section>
      <section>
        <h2>Model & verifier comparison</h2>
        <p>
          Exploratory runs on {run.config.split}. Prompt sets may differ. Use paired comparisons for
          changes.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {['Model', 'Condition', 'Verifier', 'Responses', 'Success', 'Coverage'].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {runs
                .filter((r) => r.config.split === run.config.split)
                .map((r) => (
                  <Row key={r.eval_run_id} r={r} select={() => open(r.eval_run_id, 0)} />
                ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
