import {activeJob} from './jobs.js'

export const jobPollDelay = jobs => jobs?.some(job => activeJob(job.status)) ? 2000 : 10000

// A single request per scope. Wake-ups invalidate the in-flight result before
// scheduling its replacement. Hidden pages resume immediately on visibility.
export function startJobPolling({load, onData, onError, visible, subscribe, schedule=setTimeout, unschedule=clearTimeout}) {
  let stopped=false, timer, current, requested=false
  function clearTimer() { if(timer!==undefined){unschedule(timer);timer=undefined} }
  async function refresh() {
    if(stopped || !visible() || current)return
    clearTimer()
    const controller=new AbortController()
    current=controller
    let delay=2000
    try {
      const jobs=await load(controller.signal)
      if(!stopped&&!controller.signal.aborted){onData(jobs);delay=jobPollDelay(jobs)}
    } catch(error) {
      if(!stopped&&!controller.signal.aborted)onError(error)
    } finally {
      current=null
      if(stopped)return
      if(requested){requested=false;refresh()}
      else if(visible())timer=schedule(refresh,delay)
    }
  }
  function wake() {
    clearTimer()
    if(current){requested=true;current.abort()}
    else refresh()
  }
  const unsubscribe=subscribe(wake)
  refresh()
  return {refresh:wake,stop(){stopped=true;clearTimer();current?.abort();unsubscribe()}}
}
