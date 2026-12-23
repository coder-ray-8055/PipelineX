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

test('cancelled and previous-account responses are rejected even if transport finishes', async t => {
  let finish
  t.mock.method(globalThis,'fetch',()=>new Promise(resolve=>{finish=resolve}))
  setCsrf('account-one')
  const old=apiRequest('/api/jobs')
  setCsrf('')
  setCsrf('account-two')
  finish(new Response('{"private":"previous account"}'))
  await assert.rejects(old,{name:'AbortError'})
  const controller=new AbortController()
  const cancelled=apiRequest('/api/projects',{signal:controller.signal})
  controller.abort()
  finish(new Response('[]'))
  await assert.rejects(cancelled,{name:'AbortError'})
  setCsrf('')
})

test('an old unauthorized response cannot expire a new account',async t=>{
  let finish
  t.mock.method(globalThis,'fetch',()=>new Promise(resolve=>{finish=resolve}))
  setCsrf('previous-user')
  const old=apiRequest('/api/projects')
  setCsrf('next-user')
  finish(new Response('{"detail":"Expired"}',{status:401}))
  await assert.rejects(old,{name:'AbortError'})
  setCsrf('')
})
