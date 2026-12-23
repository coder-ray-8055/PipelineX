import {lazy, Suspense, useEffect, useRef, useState} from 'react'
import {MessageCircle, X} from 'lucide-react'

const AssistantWorkspace=lazy(()=>import('../pages/AssistantWorkspace').then(module=>({default:module.AssistantWorkspace})))

export default function AssistantPanel({dataset,version,sheet}) {
  const [open,setOpen]=useState(false),button=useRef(null),close=useRef(null)
  const restoreFocus=useRef(false)
  useEffect(()=>{
    if(open)close.current?.focus()
    else if(restoreFocus.current){button.current?.focus();restoreFocus.current=false}
  },[open])
  function dismiss(){restoreFocus.current=true;setOpen(false)}
  return <div className="assistant-launcher">{open?<section id="data-assistant-panel" aria-label="Data assistant panel" className="assistant-drawer" onKeyDown={event=>{if(event.key==='Escape')dismiss()}}><div className="job-heading"><h2>Data assistant</h2><button ref={close} className="button" onClick={dismiss} aria-label="Close assistant"><X size={18}/></button></div><Suspense fallback={<p role="status">Opening data assistant…</p>}><AssistantWorkspace embedded initialDataset={dataset} initialVersion={version} initialSheet={sheet}/></Suspense></section>:<button ref={button} className="button primary" aria-expanded={false} onClick={()=>setOpen(true)}><MessageCircle size={18}/> Ask your data</button>}</div>
}
