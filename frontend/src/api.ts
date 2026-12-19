export type Scheme = {
  scheme_id: string
  official_name: string
  version: string
  status: string
  downloaded_at?: string
}
export type Evidence = {
  chunk_id: string
  scheme_id: string
  document_id: string
  source_filename: string
  source_url: string | null
  page_number: number
  quote: string
  score: number
  is_synthetic_fixture: boolean
  downloaded_at: string | null
}
export type Registry = { schemes: Scheme[], vectors: number, embedder: string }
type Request = { query: string, scheme_id?: string, language?: 'en'|'hi'|'bn'|'auto', top_k?: number }

export function client(base = '/api') {
  async function call<T>(route: string, body?: object): Promise<T> {
    const response = await fetch(base + route, body ? {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
    } : {})
    if (!response.ok) {
      const data = await response.json().catch(() => ({}))
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the request and API server.')
    }
    return response.json()
  }
  return {
    health: () => call<{status: string, mode: 'real'|'fixture', index_ready: boolean, vectors: number}>('/health'),
    registry: () => call<Registry>('/schemes'),
    ingest: () => call<{actions: Record<string,string>}>('/ingestion', {}),
    retrieve: (request: Request) => call<Evidence[]>('/retrieve', request)
  }
}
