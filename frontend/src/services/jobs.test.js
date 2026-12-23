import test from 'node:test'
import assert from 'node:assert/strict'
import {activeJob,waitForJob,submitJob,runJob,savedWorkPath} from './jobs.js'
import {canStartConversation} from './assistant.js'

test('assistant supports the active version and requires a worksheet for Excel',()=>{
  assert.equal(canStartConversation('project','csv',[],''),true)
  assert.equal(canStartConversation('project','excel',['Sales','Costs'],''),false)
  assert.equal(canStartConversation('project','excel',['Sales','Costs'],'Sales'),true)
  assert.equal(canStartConversation('project','',[],''),false)
})

test('saved result links retain exact artifact, worksheet and prepared features',()=>{
  const job={dataset_id:'d',version_id:'v',sheet:'Sales 2026'}
  const report={id:'r',preparation_id:'p',feature_id:'f',source_run_id:'a',pipeline_id:'w'}
  for(const kind of ['automl','optimization','evaluation','explanation','prediction','export','workflow']){
    const url=new URL(savedWorkPath({...job,kind},report),'http://localhost')
    assert.equal(url.searchParams.get('sheet'),job.sheet)
    assert.equal(url.searchParams.get(kind==='automl'?'run':'result'),'r')
    if(kind==='automl')assert.equal(url.searchParams.get('feature'),'f')
    if(kind==='workflow')assert.equal(url.searchParams.get('pipeline'),'w')
    if(kind==='optimization')assert.match(url.pathname,/\/a\/optimization$/)
  }
})

test('job polling recognizes cancellation and approval boundaries',async t=>{
  assert.equal(activeJob('cancel_requested'),true)
  assert.equal(activeJob('awaiting_approval'),false)
  assert.equal((await waitForJob({status:'succeeded'})).status,'succeeded')
  const controller=new AbortController();controller.abort()
  await assert.rejects(waitForJob({status:'queued'},controller.signal),{name:'AbortError'})
})

test('ambiguous submission keeps the same request identity for retry',async t=>{
  const storage=new Map()
  t.mock.method(globalThis,'fetch',async (url,options)=>{
    observed.push(JSON.parse(options.body));if(observed.length===1)throw new Error('synthetic network failure')
    return new Response(JSON.stringify({id:'saved-job',status:'queued'}),{status:202})
  })
  const observed=[]
  const original=globalThis.sessionStorage
  globalThis.sessionStorage={getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)}
  try {
    const op={kind:'automl',settings:{candidates:['dummy']}}
    await assert.rejects(submitJob('dataset','version',null,op))
    assert.equal((await submitJob('dataset','version',null,op)).id,'saved-job')
    assert.equal(observed[0].request_id,observed[1].request_id)
    assert.equal(observed[0].approved,true)
    assert.equal(storage.size,2)
  }finally{globalThis.sessionStorage=original}
})

test('lost completed result retains request identity until result retrieval succeeds',async t=>{
  const storage=new Map(),requests=[]
  const original=globalThis.sessionStorage
  globalThis.sessionStorage={getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)}
  let resultCalls=0
  t.mock.method(globalThis,'fetch',async(url,options)=>{
    if(url.endsWith('/api/jobs')){
      requests.push(JSON.parse(options.body).request_id)
      return new Response(JSON.stringify({id:'saved-job',status:'succeeded',result_reference:{id:'report'}}),{status:202})
    }
    if(++resultCalls===1)throw new Error('lost completed result response')
    return new Response(JSON.stringify({id:'report'}),{status:200})
  })
  try {
    const op={kind:'automl',settings:{candidates:['dummy']}}
    await assert.rejects(runJob('dataset','version',null,op))
    assert.equal((await runJob('dataset','version',null,op)).id,'report')
    assert.equal(requests[0],requests[1])
    assert.equal(storage.size,0)
    await runJob('dataset','version',null,op)
    assert.notEqual(requests[2],requests[1])
  }finally{globalThis.sessionStorage=original}
})

test('leaving an active job wait preserves the accepted receipt and submits no duplicate fit',async t=>{
  const storage=new Map(),requests=[]
  const original=globalThis.sessionStorage
  globalThis.sessionStorage={getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)}
  const controller=new AbortController()
  t.mock.method(globalThis,'fetch',async(url,options)=>{
    if(url.endsWith('/api/jobs')){
      requests.push(JSON.parse(options.body).request_id)
      if(requests.length===1){
        setImmediate(()=>controller.abort())
        return new Response(JSON.stringify({id:'saved-job',status:'running'}),{status:202})
      }
      return new Response(JSON.stringify({id:'saved-job',status:'succeeded',result_reference:{id:'report'}}),{status:202})
    }
    assert.equal(url.endsWith('/result'),true)
    return new Response(JSON.stringify({id:'report'}))
  })
  try {
    const operation={kind:'automl',settings:{candidates:['dummy']}}
    await assert.rejects(runJob('dataset','version',null,operation,controller.signal),{name:'AbortError'})
    assert.equal(storage.size,2)
    assert.equal((await runJob('dataset','version',null,operation)).id,'report')
    assert.equal(requests[0],requests[1])
    assert.equal(storage.size,0)
  }finally{globalThis.sessionStorage=original}
})
