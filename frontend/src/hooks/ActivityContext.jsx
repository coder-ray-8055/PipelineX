import {createContext, useContext, useEffect, useRef, useState} from 'react'
import {listJobs} from '../services/jobs'
import {startJobPolling} from '../services/jobPolling'

const ActivityContext=createContext(null)

export function useJobs(project, enabled=true) {
  const [state,setState]=useState({project,jobs:null,error:''})
  const polling=useRef(null)
  useEffect(()=>{
    if(!enabled)return
    setState({project,jobs:null,error:''})
    const watcher=startJobPolling({
      load:signal=>listJobs(project,signal),
      onData:jobs=>setState(previous=>previous.project===project&&JSON.stringify(previous.jobs)===JSON.stringify(jobs)&&!previous.error?previous:{project,jobs,error:''}),
      onError:error=>setState(previous=>({...previous,project,error:error.message})),
      visible:()=>!document.hidden,
      subscribe:wake=>{
        document.addEventListener('visibilitychange',wake)
        window.addEventListener('pipelinex:jobs-changed',wake)
        window.addEventListener('online',wake)
        return()=>{
          document.removeEventListener('visibilitychange',wake)
          window.removeEventListener('pipelinex:jobs-changed',wake)
          window.removeEventListener('online',wake)
        }
      },
    })
    polling.current=watcher
    return()=>{watcher.stop();polling.current=null}
  },[project,enabled])
  const current=enabled&&state.project===project?state:{jobs:null,error:''}
  return {...current,refresh:()=>polling.current?.refresh()}
}

export function ActivityProvider({children,enabled}) {
  const activity=useJobs(null,enabled)
  return <ActivityContext.Provider value={enabled?activity:null}>{children}</ActivityContext.Provider>
}

export const useActivity=()=>useContext(ActivityContext)
