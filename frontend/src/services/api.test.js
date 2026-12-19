import test from 'node:test'
import assert from 'node:assert/strict'
import { apiRequest, setCsrf } from './api.js'

test('private requests include cookies, CSRF and unique operation identities', async t => {
  const calls=[]
  t.mock.method(globalThis,'fetch',async (url,options)=>{calls.push(options);return new Response('{}')})
  setCsrf('synthetic-csrf')
  await apiRequest('/api/datasets/example/profile',{method:'POST'})
  await apiRequest('/api/datasets/example/profile',{method:'POST'})
  assert.equal(calls[0].credentials,'include')
  assert.equal(calls[0].headers.get('X-CSRF-Token'),'synthetic-csrf')
  assert.match(calls[0].headers.get('X-Operation-ID'),/^[a-f0-9]{32}$/)
  assert.notEqual(calls[0].headers.get('X-Operation-ID'),calls[1].headers.get('X-Operation-ID'))
  setCsrf('')
  await apiRequest('/api/projects',{method:'POST'})
  assert.equal(calls[2].headers.has('X-CSRF-Token'),false)
})
