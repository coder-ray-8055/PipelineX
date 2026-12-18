import {useEffect,useState} from 'react'
import {datasetRequest} from '../services/datasets'

export function useWorkflowOptions(datasetId, version, sheet, suffix, query='') {
  const [state,setState]=useState({})
  const url=version && suffix && '/'+datasetId+'/versions/'+version+'/'+suffix+'?'+new URLSearchParams({
    ...(sheet===null ? {} : {sheet}), ...Object.fromEntries(new URLSearchParams(query)),
  })
  useEffect(()=>{
    if (!url) return
    const controller=new AbortController()
    datasetRequest(url,{signal:controller.signal}).then(value=>setState({url,value}))
      .catch(error=>{if (error.name!=='AbortError') setState({url,error:error.message})})
    return ()=>controller.abort()
  },[url])
  return state.url===url ? state : {}
}
