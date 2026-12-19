import { useEffect, useState } from 'react'
export const languages = { en: 'English', hi: 'हिन्दी', bn: 'বাংলা' }
export const variants = ['canonical', 'paraphrase', 'false_premise']
export type Recipe = {
  remediation_id: string
  retrieval_top_k: number
  frozen_at: string
  config_sha256: string
  template_version: string
}
export type Run = {
  eval_run_id: string
  experiment_run_id: string
  status: string
  verifier_mode: string
  verifier_model: string
  config: { target_model: string; split: string; total: number; remediation?: Recipe }
}
export type Experiment = {
  run_id: string
  provider: string
  status: string
  model: string
  split: string
  succeeded: number
  errors: number
  total: number
  config: { remediation?: Recipe }
}
export type Ratio = { value: number | null; numerator: number; denominator: number }
export type Stats = {
  responses: number
  evaluable: number
  verdict_counts: Record<string, number>
  answer_success_rate: Ratio
  linguistic_parity_gap: Ratio & { en_minus_hi: Ratio; en_minus_bn: Ratio }
  hallucination_rate: Ratio
  unsupported_claim_rate: Ratio
  required_fact_completeness: Ratio
  adversarial_break_rate: Ratio
  false_premise_correction_rate: Ratio
  critical_failure_rate: Ratio
}
export type Report = {
  overall: Stats
  by: { language: Record<string, Stats> }
  human_annotations: number
}
export type Case = {
  prompt_id: string
  response_id: string
  language: string
  variant: string
  scheme_id: string
  verdict: string
  severity: string
  language_drift: boolean
  detected_language: string
  raw_text: string
  question: string
  error_code: string
  premise_status: string | null
  claims: { claim_text: string; start: number; end: number; label: string; rationale: string }[]
  explanation: { facts?: { fact: string; status: string }[]; reason: string }
  verified_citations: {
    quote: string
    source_url: string
    source_filename: string
    page_number: number
    kind: string
  }[]
}
export type Validation = {
  progress: number
  per_language: Record<string, number>
  precision: Ratio
  recall: Ratio
  f1: Ratio
  confusion_matrix: Record<string, number>
  disagreements: { prompt_id: string; automated: string; human: string; annotator_id: string }[]
}
export type Comparison = {
  overall: { counts: Record<string, number>; baseline: Stats; remediated: Stats; delta: Stats }
  pairs: { prompt_id: string; before: string; after: string; outcome: string }[]
  by: Record<string, Record<string, { counts: Record<string, number> }>>
}
export const pct = (r?: Pick<Ratio, 'value'>, signed = false) =>
  r?.value == null
    ? '—'
    : (signed && r.value > 0 ? '+' : '') + Number((100 * r.value).toFixed(1)) + (signed ? ' pp' : '%')
export const label = (s: string) => s.replaceAll('_', ' ')
export async function api<T>(path: string, body?: object): Promise<T> {
  const r = await fetch(
    '/api/' + path,
    body
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
      : {},
  )
  const data = await r.json().catch(() => null)
  if (!r.ok || data === null)
    throw Error(
      typeof data?.detail === 'string'
        ? data.detail
        : 'Request failed. Check inputs and API availability.',
    )
  return data
}
export function useData<T>(path: string, refresh = 0, period = 0) {
  const [state, set] = useState<{ path: string; data?: T; error?: string }>({ path })
  useEffect(() => {
    if (!path) return
    let active = true,
      timer: number
    async function load() {
      try {
        const data = await api<T>(path)
        if (active) set({ path, data })
      } catch (e) {
        if (active) set({ path, error: (e as Error).message })
      }
      if (active && period) timer = window.setTimeout(load, period)
    }
    void load()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [path, refresh, period])
  return state.path === path ? state : ({ path } as typeof state)
}
export const description = (r: Run) =>
  [
    r.config.target_model,
    r.config.split,
    r.verifier_mode,
    r.config.remediation?.remediation_id || 'Baseline',
    r.eval_run_id.slice(0, 11),
  ].join(' · ')
export type ViewProps = {
  runs: Run[]
  run?: Run
  open: (id: string, page: number) => void
  refresh: () => void
  tick: number
}
