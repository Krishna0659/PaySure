import test from 'node:test'
import assert from 'node:assert/strict'
import { readClientConfig } from '../src/lib/config.shared.js'
const base = { VITE_API_URL: 'http://localhost:8000/', VITE_CLERK_PUBLISHABLE_KEY: 'pk_test_fixture' }
test('documented variables produce REST and WebSocket origins', () => {
  assert.deepEqual(readClientConfig(base), { apiOrigin: 'http://localhost:8000', websocketOrigin: 'ws://localhost:8000', publishableKey: 'pk_test_fixture' })
})
test('missing or stale API configuration fails before requests', () => {
  assert.throws(() => readClientConfig({ ...base, VITE_API_URL: '' }), /VITE_API_URL/)
  assert.throws(() => readClientConfig({ ...base, VITE_API_BASE_URL: 'http://localhost:8000' }), /removed/)
  for (const url of ['http://example.com/api/v1', 'http://user:pass@example.com', 'javascript:alert(1)']) {
    assert.throws(() => readClientConfig({ ...base, VITE_API_URL: url }), /VITE_API_URL/)
  }
})
test('secure deployments derive wss and validate explicit WebSocket URLs', () => {
  assert.equal(readClientConfig({ ...base, VITE_API_URL: 'https://api.example.com' }).websocketOrigin, 'wss://api.example.com')
  assert.throws(() => readClientConfig({ ...base, VITE_WS_URL: 'https://api.example.com' }), /VITE_WS_URL/)
  assert.throws(() => readClientConfig({ ...base, VITE_CLERK_PUBLISHABLE_KEY: '' }), /publishable key/)
})
