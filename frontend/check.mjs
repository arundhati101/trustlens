import {client} from './src/api.ts'
import assert from 'node:assert/strict'
import {createServer} from 'vite'
import {fileURLToPath} from 'node:url'

const server = await createServer({
  root: fileURLToPath(new URL('.', import.meta.url)),
  server: {host:'127.0.0.1', port: 5199, proxy: {
    '/api': process.argv[2]?.replace(/\/api$/, '') || 'http://127.0.0.1:8000'
  }}
})
await server.listen()
try {
await check(client(server.resolvedUrls.local[0] + 'api'))
} finally {
  await server.close()
}

async function check(api) {
assert.equal((await api.health()).status,'ok')
const status = await api.registry()
assert.equal(status.schemes.length,4)
if (status.vectors) {
  const hits = await api.retrieve({query:'documents', top_k:1})
  assert.ok(hits[0].quote.length)
}
console.log('Connected', status.vectors)
}
