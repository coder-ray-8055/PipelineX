import {useEffect,useRef} from 'react'
import {jobResult,runJob,waitForJob} from '../services/jobs'

// Leaving a page stops the foreground wait. The accepted server job and its
// recovery receipt remain available through Activity.
export default function useJobRunner(){
  const controller=useRef(null)
  useEffect(()=>{
    const current=new AbortController()
    controller.current=current
    return()=>current.abort()
  },[])
  return {
    run:(dataset,version,sheet,operation)=>runJob(dataset,version,sheet,operation,controller.current?.signal),
    wait:job=>waitForJob(job,controller.current?.signal),
    result:id=>jobResult(id,controller.current?.signal),
  }
}
