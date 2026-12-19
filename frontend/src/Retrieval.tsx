import { useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { client, type Evidence, type Registry } from './api'

const api = client()

export function Retrieval() {
  const [registry, setRegistry] = useState<Registry>()
  const [scheme, setScheme] = useState('')
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<Evidence[]>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)

  async function run(action: 'load'|'index'|'search') {
    setBusy(true)
    setError('')
    setHits(undefined)
    try {
      await api.health()
      if (action === 'index') {
        const {actions} = await api.ingest()
        const failed = Object.entries(actions).filter(([,v]) => !['UNCHANGED','INGESTED'].includes(v))
        if (failed.length) setError(failed.map(pair => pair.join(' · ')).join(', '))
      }
      setRegistry(await api.registry())
      if (action === 'search') setHits(await api.retrieve({
        query: query.trim(), scheme_id: scheme || undefined, top_k: 3
      }))
    } catch (e) {
      setRegistry(undefined)
      setError(e instanceof Error && !(e instanceof TypeError) ? e.message : 'Cannot reach the API. Check both local servers and refresh.')
    } finally { setBusy(false) }
  }
  useEffect(() => { void run('load') }, [])

  return <section className="retrieval">
    <h2><Search/>Guideline retrieval</h2>
    <p>Search historical guidelines in English, Hindi or Bengali. Matches are passages, not eligibility decisions.</p>
    <form onSubmit={event => {event.preventDefault(); void run('search')}}>
      <fieldset disabled={busy}>
        <select aria-label="Scheme" value={scheme} onChange={e => {setScheme(e.target.value); setHits(undefined)}}>
          <option value="">All schemes</option>
          {registry?.schemes.map(s => <option key={s.scheme_id} value={s.scheme_id}>
            {s.official_name} · {s.version} · {s.status}
          </option>)}
        </select>
        <div className="search">
          <input required maxLength={500} aria-label="Evidence query" placeholder="Which documents are required?" value={query}
            onChange={e => {setQuery(e.target.value); setHits(undefined)}}/>
          <button disabled={!query.trim()}>Search</button>
        </div>
        <div className="search">
          <span role="status">{busy ? 'Working…' : registry &&
            <>{registry.embedder === 'test' ? 'TEST EMBEDDINGS' : 'API connected'} · {registry.vectors} indexed passages</>}</span>
          <button type="button" onClick={() => run('index')}>Index local PDFs</button>
          <button type="button" onClick={() => run('load')}>Refresh</button>
        </div>
      </fieldset>
    </form>
    {error && <p role="alert">{error}</p>}
    {hits?.length === 0 && <p>No indexed passages for this scheme.</p>}
    {hits?.map(hit => <article key={hit.chunk_id}>
      <strong>{hit.is_synthetic_fixture ? 'SYNTHETIC_TEST_FIXTURE' : !hit.downloaded_at ? 'Unverified local file' : ''}
        {' '}{hit.source_filename} · Page {hit.page_number} · Similarity {hit.score.toFixed(3)}</strong>
      <blockquote>{hit.quote}</blockquote>
      {hit.source_url && hit.downloaded_at && <a href={hit.source_url + '#page=' + hit.page_number}>Open guideline ↗</a>}
    </article>)}
  </section>
}
