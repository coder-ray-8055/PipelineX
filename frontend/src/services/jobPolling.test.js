import test from 'node:test'
import assert from 'node:assert/strict'
import {startJobPolling,jobPollDelay} from './jobPolling.js'

const settle=()=>new Promise(resolve=>setImmediate(resolve))
function harness(){
  const calls=[],data=[],errors=[],timers=[]
  let visible=true,wake,unsubscribed=false
  const watcher=startJobPolling({
    load:signal=>new Promise((resolve,reject)=>calls.push({signal,resolve,reject})),
    onData:value=>data.push(value),onError:error=>errors.push(error.message),
    visible:()=>visible,subscribe:callback=>{wake=callback;return()=>{unsubscribed=true}},
    schedule:(fn,delay)=>{const timer={fn,delay};timers.push(timer);return timer},
    unschedule:timer=>{const index=timers.indexOf(timer);if(index>=0)timers.splice(index,1)},
  })
  return {watcher,calls,data,errors,timers,show:value=>{visible=value;wake()},wake:()=>wake(),unsubscribed:()=>unsubscribed}
}

test('active jobs poll quickly and completed histories slow down',async()=>{
  const h=harness()
  assert.equal(h.calls.length,1)
  h.calls[0].resolve([{status:'running'}])
  await settle()
  assert.equal(h.timers[0].delay,2000)
  h.timers.shift().fn()
  h.calls[1].resolve([{status:'succeeded'}])
  await settle()
  assert.equal(h.timers[0].delay,10000)
  assert.equal(jobPollDelay([{status:'awaiting_approval'}]),10000)
  h.watcher.stop()
  assert.equal(h.timers.length,0)
  assert.equal(h.unsubscribed(),true)
})

test('refresh never overlaps, ignores stale results, and resumes on visibility',async()=>{
  const h=harness()
  h.wake();h.wake()
  assert.equal(h.calls.length,1)
  assert.equal(h.calls[0].signal.aborted,true)
  h.calls[0].resolve([{status:'failed'}])
  await settle()
  assert.deepEqual(h.data,[])
  assert.equal(h.calls.length,2)
  h.show(false)
  h.calls[1].resolve([])
  await settle()
  assert.equal(h.calls.length,2)
  assert.deepEqual(h.timers,[])
  h.show(true)
  assert.equal(h.calls.length,3)
  h.calls[2].resolve([{status:'running'}])
  await settle()
  assert.equal(h.data.length,1)
  h.watcher.stop()
})

test('transport failure retries, then cleanup prevents late publication',async()=>{
  const h=harness()
  h.calls[0].reject(new Error('offline'))
  await settle()
  assert.deepEqual(h.errors,['offline'])
  assert.equal(h.timers[0].delay,2000)
  h.timers.shift().fn()
  h.watcher.stop()
  assert.equal(h.calls[1].signal.aborted,true)
  h.calls[1].resolve([{status:'succeeded'}])
  await settle()
  assert.deepEqual(h.data,[])
  assert.deepEqual(h.timers,[])
})
