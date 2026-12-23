import { submitJob, retryJob } from '../services/jobs'
import useJobRunner from '../hooks/useJobRunner'
import {useEffect,useState} from 'react'
import {Link,useParams,useSearchParams} from 'react-router-dom'
import WorkflowCanvas from '../components/WorkflowCanvas'
import PipelineStagePanel from '../components/PipelineStagePanel'
import {datasetRequest} from '../services/datasets'
import {pipelineRequest,requestId} from '../services/pipelines'
import {artifactLink,connect,defaults,labels} from './pipelineGraph'
import {connectionError} from './pipelineOptions'

export default function PipelineWorkspace() {
  const {run:runJob,wait:waitForJob,result:jobResult}=useJobRunner()
  const {datasetId} = useParams()
  const [params] = useSearchParams()
  const sheet = params.get('sheet')
  const [versions,setVersions] = useState([])
  const [saved,setSaved] = useState([])
  const [workflow,setWorkflow] = useState(null)
  const [draft,setDraft] = useState(null)
  const [selected,setSelected] = useState('source')
  const [run,setRun] = useState(null)
  const [pausedJob,setPausedJob]=useState(null)
  const [history,setHistory] = useState([])
  const [preview,setPreview] = useState(null)
  const [approved,setApproved] = useState(false)
  const [busy,setBusy] = useState('Loading workflows…')
  const [error,setError] = useState('')
  const [remove,setRemove] = useState(false)
  const [pauseAfterStage,setPauseAfterStage] = useState(false)
  function newDraft(version) {
    return {name:'My workflow',sheet,version_id:version,
      nodes:[{id:'source',stage:'source',config:{},x:24,y:24}],edges:[]}
  }

  useEffect(()=>{
    const controller = new AbortController()
    const query = new URLSearchParams(sheet ? {sheet} : {})
    Promise.all([pipelineRequest(datasetId),datasetRequest('/'+datasetId+'/versions?'+query,{signal:controller.signal})])
      .then(async ([items,list])=>{
        if (controller.signal.aborted) return
        setSaved(items.filter(item=>item.definition.sheet===sheet));setVersions(list.versions);setDraft(newDraft(list.active))
        setWorkflow(null);setSelected('source');setHistory([]);setRun(null);setPreview(null);setApproved(false)
        const id=params.get('pipeline'),result=params.get('result')
        if(id&&result){
          const [item,runs,report]=await Promise.all([pipelineRequest(datasetId,'/'+id),pipelineRequest(datasetId,'/'+id+'/runs'),pipelineRequest(datasetId,'/'+id+'/runs/'+result)])
          if(controller.signal.aborted)return
          if(item.definition.sheet!==sheet)throw new Error('This workflow belongs to another worksheet.')
          setWorkflow(item);setDraft(item.definition);setHistory(runs);setRun(report)
        }
      }).catch(reason=>{if (!controller.signal.aborted) setError(reason.message)})
      .finally(()=>{if (!controller.signal.aborted) setBusy('')})
    return ()=>controller.abort()
  },[datasetId,sheet,params.get('pipeline'),params.get('result')])

  async function action(message,operation) {
    setBusy(message);setError('')
    try {await operation()} catch (reason) {setError(reason.message)}
    finally {setBusy('')}
  }

  function edit(updater) {
    setDraft(updater);setPreview(null);setApproved(false)
  }

  function changeNode(id, changes) {
    edit(old=>({...old,nodes:old.nodes.map(node=>node.id===id ? {...node,...changes} : node)}))
  }

  function connectStages(source,target) {
    const issue=connectionError(draft.nodes,draft.edges,source,target)
    setError(issue)
    if (!issue) edit(old=>({...old,edges:connect(old.edges,source,target)}))
  }

  function add(stage) {
    const id=stage+'-'+requestId().slice(0,6)
    edit(old=>({...old,nodes:[...old.nodes,{id,stage,config:structuredClone(defaults[stage] ?? {}),
      x:24+(old.nodes.length%3)*212,y:24+Math.floor(old.nodes.length/3)*96}]}))
    setSelected(id)
  }

  async function save() {
    if (workflow && JSON.stringify(workflow.definition)===JSON.stringify(draft)) return workflow
    const current=await pipelineRequest(datasetId,workflow ? '/'+workflow.id : '',workflow ? 'PATCH' : 'POST',
      workflow ? {...draft,revision:workflow.revision} : draft)
    setWorkflow(current);setDraft(current.definition)
    setSaved((await pipelineRequest(datasetId)).filter(item=>item.definition.sheet===sheet))
    return current
  }

  function showPreview(targets) {
    action('Checking the workflow…',async()=>{
      const current=await save()
      const value=await pipelineRequest(datasetId,'/'+current.id+'/validate','POST',{revision:current.revision,targets})
      setPreview({...value,targets,request_id:requestId()});setApproved(false)
    })
  }

  async function dispatch(workflowId,current,node,retry=false) {
    const path='/'+workflowId+'/runs/'+current.id
    try {
      return await runJob(datasetId,current.snapshot.definition.version_id,sheet,{kind:'workflow',pipeline_id:workflowId,run_id:current.id,node,retry})
    } catch (error) {
      setRun(await pipelineRequest(datasetId,path).catch(()=>current))
      throw error
    }
  }

  async function resume(workflowId,current) {
    setRun(current)
    const waiting=pausedJob?.run===current.id ? await retryJob(pausedJob.id) : await submitJob(datasetId,current.snapshot.definition.version_id,sheet,{kind:'workflow',pipeline_id:workflowId,run_id:current.id,pause_after_stage:pauseAfterStage})
    const finished=await waitForJob(waiting)
    if(finished.result_reference)setRun(await jobResult(finished.id))
    setPausedJob(finished.status==='awaiting_approval'?{id:finished.id,run:current.id}:null)
    if(!finished.result_reference)throw new Error(finished.error||'Check Activity for the workflow status.')
    setHistory(await pipelineRequest(datasetId,'/'+workflowId+'/runs'))
  }

  function start() {
    action('Running workflow stages…',async()=>{
      const active=await pipelineRequest(datasetId,'/'+workflow.id+'/runs','POST',{
        revision:workflow.revision,targets:preview.targets,preview_identity:preview.identity,
        authorize_fitting:approved,request_id:preview.request_id,
      })
      setPreview(null)
      await resume(workflow.id,active)
    })
  }

  const node=draft?.nodes.find(item=>item.id===selected)
  const statuses=Object.fromEntries(Object.entries(run?.states ?? {}).map(([id,state])=>[id,state.status]))
  return <section className="workspace shell data-workspace overview automl">
    <p className="eyebrow">Workflow builder</p><h1>Build your workflow.</h1>
    <p className="section-lead">Connect stages for one worksheet. Submitted stages continue while the local service is running. Review required approvals from Activity.</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {draft && <fieldset disabled={Boolean(busy)} className="pipeline-fieldset">
      <section className="data-panel"><h2>Saved workflows</h2>
        <label className="data-field">Open workflow<select value={workflow?.id ?? ''} onChange={e=>{
          const id=e.target.value
          action('Opening workflow…',async()=>{
            const item=id ? await pipelineRequest(datasetId,'/'+id) : null
            setWorkflow(item);setDraft(item?.definition ?? newDraft(draft.version_id))
            setSelected(item?.definition.nodes.find(n=>n.stage==='source').id ?? 'source')
            setRun(null);setPreview(null);setRemove(false)
            setHistory(item ? await pipelineRequest(datasetId,'/'+item.id+'/runs') : [])
          })
        }}><option value="">New workflow</option>{saved.map(item=><option key={item.id} value={item.id}>{item.definition.name}</option>)}</select></label>
        <label className="data-field">Workflow name<input value={draft.name} onChange={e=>edit(old=>({...old,name:e.target.value}))}/></label>
        <label className="data-field">Starting worksheet version<select value={draft.version_id}
          onChange={e=>edit(old=>({...old,version_id:e.target.value}))}>
          {versions.map(version=><option key={version.id} value={version.id}>{version.id}</option>)}</select></label>
        <div className="clean-inline"><button className="button primary" onClick={()=>action('Saving workflow…',save)}>Save workflow</button>
          {workflow && <button className="button" onClick={()=>setRemove(true)}>Remove workflow</button>}</div>
        {remove && <div className="clean-inline"><p>Remove this workflow from your saved list?</p>
          <button className="button" onClick={()=>setRemove(false)}>Keep workflow</button>
          <button className="button" onClick={()=>action('Removing workflow…',async()=>{
            await pipelineRequest(datasetId,'/'+workflow.id,'DELETE')
            setSaved(items=>items.filter(item=>item.id!==workflow.id));setWorkflow(null)
            setDraft(newDraft(draft.version_id));setRun(null);setHistory([]);setPreview(null);setRemove(false)
          })}>Confirm removal</button></div>}
      </section>
      <section className="data-panel"><h2>Add a stage</h2><div className="clean-inline">
        {Object.entries(labels).filter(([stage])=>stage!=='source').map(([stage,label])=>
          <button className="button" key={stage} disabled={draft.nodes.length>=24} onClick={()=>add(stage)}>{label}</button>)}</div></section>
      <WorkflowCanvas nodes={draft.nodes} edges={draft.edges} selected={selected} status={statuses}
        onConnect={connectStages}
        onSelect={setSelected} onMove={(id,x,y)=>changeNode(id,{x:Math.max(0,Math.round(x)),y:Math.max(0,Math.round(y))})}/>
      <section className="data-panel"><h2>Workflow stages</h2><ul className="data-list">
        {draft.nodes.map(item=><li key={item.id}><button className="button" aria-pressed={selected===item.id}
          onClick={()=>setSelected(item.id)}>{labels[item.stage]} · {item.id}</button> <span>{statuses[item.id] ?? 'Pending'}</span></li>)}
      </ul></section>
      {node && <PipelineStagePanel key={workflow?.id+'/'+node.id} node={node} nodes={draft.nodes} edges={draft.edges}
        datasetId={datasetId} sheet={sheet} version={draft.version_id} versions={versions} run={run}
        onUpdate={changes=>changeNode(node.id,changes)}
        onConnect={connectStages}
        onDisconnect={(source,target)=>edit(old=>({...old,edges:old.edges.filter(edge=>edge.source!==source || edge.target!==target)}))}
        onRemove={()=>{edit(old=>({...old,nodes:old.nodes.filter(item=>item.id!==node.id),
          edges:old.edges.filter(edge=>edge.source!==node.id && edge.target!==node.id)}));setSelected('source')}}/>}
      <section className="data-panel"><h2>Run your workflow</h2><div className="clean-inline">
        <button className="button" disabled={!node} onClick={()=>showPreview([node.id])}>Run stage</button>
        <button className="button primary" onClick={()=>showPreview([])}>Run workflow</button>
        {run && <button className="button" onClick={()=>action('Checking saved stage results…',async()=>{
          await resume(workflow.id,await pipelineRequest(datasetId,'/'+workflow.id+'/runs/'+run.id))
        })}>Resume run</button>}</div>
        <label className="prep-check"><input type="checkbox" checked={pauseAfterStage}
          onChange={event=>setPauseAfterStage(event.target.checked)}/>Pause after the next stage</label>
        {preview && <><h3>Execution preview</h3><ol className="data-list">{preview.stages.map(item=><li key={item.node}>
          <strong>{labels[item.stage]}</strong> · {item.action}
          {item.error && <p className="error">{item.error}</p>}</li>)}</ol>
          {preview.stages.some(item=>item.action==='fit') && <label className="prep-check">
            <input type="checkbox" checked={approved} onChange={e=>setApproved(e.target.checked)}/>Authorize fitting for this exact run.</label>}
          <button className="button primary" disabled={preview.stages.some(item=>item.error) ||
            (preview.stages.some(item=>item.action==='fit') && !approved)} onClick={start}>Start reviewed run</button></>}
      </section>
      {run && <section className="data-panel" aria-label="Stage results"><h2>Stage results</h2><ol className="data-list">
        {run.snapshot.order.map(id=>{
          const item=run.snapshot.definition.nodes.find(stage=>stage.id===id)
          const state=run.states[id]
          return <li key={id}><strong>{labels[item.stage]}</strong> · {state.status}{state.disposition ? ' · '+state.disposition : ''}
            {state.message && <p>{state.message}</p>}
            {state.artifact && <Link className="button" to={artifactLink(datasetId,run.snapshot.definition.sheet,state.artifact)}>
              {state.artifact.kind==='model' ? 'Open model evaluation' : 'Open result'}</Link>}
            {state.artifact && <details><summary>Artifact reference</summary><code>{state.artifact.id}</code></details>}
            {state.status==='failed' && <button className="button" onClick={()=>action('Retrying stage…',async()=>{
              setRun(await dispatch(workflow.id,run,id,true))
            })}>Retry {labels[item.stage]}</button>}
          </li>
        })}
      </ol></section>}
      <section className="data-panel"><h2>Execution history</h2>
        {!history.length && <p>No runs saved yet.</p>}
        <ul className="data-list">{history.map(item=><li key={item.id}><button className="button"
          onClick={()=>action('Opening saved run…',async()=>setRun(await pipelineRequest(datasetId,'/'+workflow.id+'/runs/'+item.id)))}>
          Revision {item.snapshot.revision} · {new Date(item.created_at).toLocaleString()}</button></li>)}</ul>
      </section>
    </fieldset>}
  </section>
}
