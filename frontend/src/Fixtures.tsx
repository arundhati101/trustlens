import { useEffect, useState } from 'react'
import { ArrowRight, Check, Eye, History, Languages, MessageSquareText, RefreshCw } from 'lucide-react'
const languages = { en: 'English', hi: 'Hindi', bn: 'Bengali' }
type Language = keyof typeof languages
type Sample = {
  id: string
  created_at: string
  language: Language
  model_id: string
  mode: 'fixture'
  prompt: string
  answer: string
}

async function fixtures<T>(language?: Language): Promise<T> {
  const response = await fetch(
    '/api/fixtures',
    language
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ language }),
        }
      : {},
  )
  if (!response.ok) throw new Error()
  return response.json()
}

export function Fixtures() {
  const [language, choose] = useState<Language>('en')
  const [rows, setRows] = useState<Sample[]>([])
  const [active, select] = useState<Sample>()
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState(false)

  async function load(input?: Language) {
    setBusy(true)
    setError(false)
    try {
      if (input) {
        const sample = await fixtures<Sample>(input)
        setRows((old) => [sample, ...old].slice(0, 20))
        select(sample)
      } else {
        const history = await fixtures<Sample[]>()
        setRows(history)
        select(history[0])
      }
    } catch {
      setError(true)
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => {
    void load()
  }, [])

  return (
    <>
      <h3>Synthetic language check</h3>
      <div className="grid">
        <section>
          <h2>
            <Languages />
            Fixture request
          </h2>
          <h3>Question language</h3>
          <div className="options">
            {(Object.keys(languages) as Language[]).map((key, i) => (
              <button key={key} aria-pressed={language === key} onClick={() => choose(key)}>
                <b lang={key}>{['A', 'अ', 'অ'][i]}</b>
                {languages[key]}
              </button>
            ))}
          </div>
          <button className="run" disabled={busy} onClick={() => load(language)}>
            {busy ? 'Connecting…' : 'Run fixture'}
            <ArrowRight size={18} />
          </button>
          <small>Local only · No model calls or benchmark scores</small>
        </section>
        <section className="output" aria-live="polite">
          <h2>
            <MessageSquareText />
            Fixture response
          </h2>
          {error ? (
            <div role="alert">
              Request failed. Check that the API is running and refresh the history.
            </div>
          ) : active ? (
            <>
              <h3>Question · {languages[active.language]}</h3>
              <p lang={active.language}>{active.prompt}</p>
              <h3>Scripted answer</h3>
              <p lang={active.language}>{active.answer}</p>
              <small>
                <Check size={16} />
                Saved locally · {active.model_id}
              </small>
            </>
          ) : (
            <div className="empty">
              <div className="lens">
                <Eye size={36} />
              </div>
              <strong>{busy ? 'Loading history…' : 'No response yet'}</strong>
              Choose a language and run a fixture.
            </div>
          )}
        </section>
      </div>
      <section className="history">
        <h2>
          <History />
          Recent fixtures
          <button aria-label="Refresh history" disabled={busy} onClick={() => load()}>
            <RefreshCw size={17} />
          </button>
        </h2>
        {rows.map((row) => (
          <button
            className="record"
            key={row.id}
            aria-pressed={row.id === active?.id}
            onClick={() => {
              select(row)
              choose(row.language)
              setError(false)
            }}
          >
            <strong>{languages[row.language]}</strong>
            <span lang={row.language}>{row.prompt}</span>
            <time>{new Date(row.created_at).toLocaleString()}</time>
            <ArrowRight size={16} />
          </button>
        ))}
        {!rows.length && (
          <p>
            {busy
              ? 'Loading…'
              : error
                ? 'History unavailable'
                : 'Your last 20 fixture requests will appear here.'}
          </p>
        )}
      </section>
    </>
  )
}
