import { useEffect, useState } from 'react'
import { Link, useParams, useNavigate } from 'react-router-dom'
import { apiRequest, jsonRequest } from '../services/api'
const url = id => '/api/projects' + (id ? '/'+id : '')
const labels={preparation:'Prepare data',features:'Improve features',automl:'Model comparison',optimization:'Model improvement',evaluation:'Model evaluation',explanation:'Understand predictions',prediction:'Predictions',export:'Export',workflow:'Workflow'}
function Form({initial={},save,busy}) {
  return <form className="data-panel account-form" onSubmit={event=>{event.preventDefault();save(Object.fromEntries(new FormData(event.currentTarget)))}}><label className="data-field">Project name<input name="name" defaultValue={initial.name} required maxLength={100}/></label><label className="data-field">Description<textarea name="description" defaultValue={initial.description} maxLength={1000}/></label><button className="button primary" disabled={busy}>{initial.id?'Save changes':'Create project'}</button></form>
}
export function Projects() {
  const [projects,setProjects]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  const navigate=useNavigate()
  useEffect(()=>{
    const controller=new AbortController()
    apiRequest(url(),{signal:controller.signal}).then(setProjects).catch(e=>{if(e.name!=='AbortError')setError(e.message)})
    return()=>controller.abort()
  },[])
  async function save(body){setBusy(true);setError('');try{const item=await jsonRequest(url(),'POST',body);navigate('/projects/'+item.id)}catch(e){setError(e.message)}finally{setBusy(false)}}
  return <section className="shell workspace"><p className="eyebrow">Your workspace</p><h1>My projects</h1><p className="section-lead">Keep related spreadsheets and experiments together.</p>{error&&<p role="alert" className="error">{error}</p>}<Form save={save} busy={busy}/>{projects===null?(error?null:<p role="status">Opening projects…</p>):projects.length===0?<p>No saved projects yet.</p>:<div className="data-panel">{projects.map(item=><article className="project-row" key={item.id}><h2><Link to={'/projects/'+item.id}>{item.name}</Link></h2><p>{item.description}</p></article>)}</div>}</section>
}
export function Project() {
  const {projectId}=useParams(),navigate=useNavigate(),[data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[editing,setEditing]=useState(false),[confirm,setConfirm]=useState(false)
  useEffect(()=>{
    const controller=new AbortController()
    const options={signal:controller.signal}
    setData(null);setError('')
    Promise.all([apiRequest(url(projectId),options),apiRequest(url(projectId)+'/datasets',options)])
      .then(([project,datasets])=>{if(!controller.signal.aborted)setData({project,datasets})})
      .catch(e=>{if(e.name!=='AbortError'&&!controller.signal.aborted)setError(e.message)})
    return()=>controller.abort()
  },[projectId])
  async function run(operation){setError('');setBusy(true);try{await operation()}catch(e){setError(e.message)}finally{setBusy(false)}}
  return <section className="shell workspace"><Link to="/projects">← My projects</Link>{error&&<p role="alert" className="error">{error}</p>}{!data?(error?null:<p role="status">Opening project…</p>):<><h1>{data.project.name}</h1><p className="section-lead">{data.project.description}</p><div className="workspace-actions"><Link className="button primary" to={'/workspace?project='+projectId}>Start with a spreadsheet</Link><Link className="button" to={'/projects/'+projectId+'/experiments'}>Experiment history</Link><Link className="button" to={'/projects/'+projectId+'/assistant'}>Ask your data</Link><Link className="button" to={'/projects/'+projectId+'/activity'}>Activity</Link><button className="button" onClick={()=>setEditing(!editing)}>Edit project</button></div>{editing&&<Form initial={data.project} busy={busy} save={body=>run(async()=>{const project=await jsonRequest(url(projectId),'PATCH',body);setData({...data,project});setEditing(false)})}/>}
    <h2>Saved spreadsheets</h2><div className="data-panel">{data.datasets.length===0?<p>No spreadsheets yet.</p>:data.datasets.map(item=><article key={item.id} className="project-row"><Link to={'/workspace/data?project='+projectId+'&dataset='+item.id}>{item.filename}</Link><p>{item.size_bytes.toLocaleString()} bytes</p></article>)}</div>
    <button className="button" onClick={()=>setConfirm(true)}>Remove project</button>{confirm&&<div className="data-panel"><p>Remove this project and its saved spreadsheets and results? This cannot be undone.</p><button className="button" onClick={()=>setConfirm(false)}>Keep project</button> <button className="button" disabled={busy} onClick={()=>run(async()=>{await jsonRequest(url(projectId),'DELETE',{confirmed:true});navigate('/projects')})}>Remove project and results</button></div>}</>}</section>
}
export function Experiments() {
  const {projectId,experimentId}=useParams(),[items,setItems]=useState(null),[error,setError]=useState(''),[selected,setSelected]=useState([]),[comparison,setComparison]=useState(null),[operations,setOperations]=useState([])
  const base=url(projectId)+'/experiments'
  useEffect(()=>{
    const controller=new AbortController()
    const options={signal:controller.signal}
    const fail=e=>{if(e.name!=='AbortError'&&!controller.signal.aborted)setError(e.message)}
    setItems(null);setSelected([]);setComparison(null);setOperations([]);setError('')
    if(!experimentId)apiRequest(base+'/operations',options).then(value=>{if(!controller.signal.aborted)setOperations(value)}).catch(fail)
    apiRequest(base+(experimentId?'/'+experimentId:''),options).then(value=>{if(!controller.signal.aborted)setItems(value)}).catch(fail)
    return()=>controller.abort()
  },[base,experimentId])
  async function compare(){try{setComparison(await jsonRequest(base+'/compare','POST',{ids:selected}))}catch(e){setError(e.message)}}
  return <section className="shell workspace"><Link to={'/projects/'+projectId}>← Project</Link><h1>{experimentId?'Experiment details':'Experiment history'}</h1><p className="section-lead">Review saved results and their source information.</p>{error&&<p role="alert" className="error">{error}</p>}{(items===null || (experimentId ? Array.isArray(items) || items.id!==experimentId : !Array.isArray(items)))?(error?null:<p role="status">Opening history…</p>):experimentId?<><Experiment item={items}/><ArtifactLinks item={items}/><Link className="button" to={'/workspace/data?project='+projectId+'&dataset='+items.dataset_id}>Open source spreadsheet</Link></>:<><div className="data-panel">{items.length===0?<p>No saved experiments yet.</p>:items.map(item=><div className="project-row" key={item.id}><label><input type="checkbox" checked={selected.includes(item.id)} disabled={!selected.includes(item.id)&&selected.length>=8} onChange={e=>{setSelected(e.target.checked?[...selected,item.id]:selected.filter(id=>id!==item.id));setComparison(null)}}/> Select for comparison</label><h2><Link to={'/projects/'+projectId+'/experiments/'+item.id}>{labels[item.kind]||item.kind}</Link></h2><p>{item.status} · {new Date(item.created_at).toLocaleString()}</p></div>)}</div><button className="button primary" disabled={selected.length<2} onClick={compare}>Compare selected results</button>{operations.length>0&&<details className="data-panel"><summary>Recent operation activity</summary>{operations.map(item=><p key={item.id}>{item.status} · {new Date(item.created_at).toLocaleString()}{item.status==='interrupted'?' · Review saved results before retrying.':''}</p>)}</details>}{comparison&&<div className="data-panel"><p role="status">{comparison.message}</p>{comparison.experiments.map(item=><Experiment key={item.id} item={item}/>)}</div>}</>}</section>
}
function Experiment({item}) {return <article className="data-panel"><h2>{labels[item.kind]||item.kind}</h2><p>{item.status} · {new Date(item.created_at).toLocaleString()}</p><p>Worksheet {item.sheet||'Default'} · Version {item.version_id||'Not recorded'}</p>{item.details?.candidates?.map(candidate=><p key={candidate.id}>{candidate.name||candidate.id}: {candidate.mean??'Unavailable'} ({candidate.status})</p>)}{item.optimized_score!=null&&<p>Development score: {item.optimized_score}</p>}<details><summary>Technical details and source references</summary><pre className="experiment-json">{JSON.stringify(item.details,null,2)}</pre></details></article>}

function ArtifactLinks({item}) {
  if (!item.version_id) return null
  const root='/workspace/data/'+item.dataset_id+'/versions/'+item.version_id
  const params=new URLSearchParams(item.sheet?{sheet:item.sheet}:{})
  if (item.kind==='automl' || item.kind==='optimization') {
    const auto=item.kind==='automl'?item.artifact_id:item.details.source_run_id
    params.set('auto',auto)
    if (item.kind==='optimization') params.set('opt',item.artifact_id)
    const comparisonParams=new URLSearchParams(params)
    comparisonParams.set('run',auto)
    if(item.details.preparation_id) comparisonParams.set('preparation',item.details.preparation_id)
    if(item.details.feature_id) comparisonParams.set('feature',item.details.feature_id)
    return <div className="workspace-actions"><Link className="button" to={root+'/automl?'+comparisonParams}>Open model comparison</Link><Link className="button" to={root+'/predictions?'+params}>Make predictions</Link><Link className="button" to={root+'/exports?'+params}>Download trained model</Link></div>
  }
  if (['evaluation','explanation','prediction','export'].includes(item.kind)) {
    const pages={evaluation:'evaluations',explanation:'explanations',prediction:'predictions',export:'exports'}
    params.set('result',item.artifact_id)
    return <Link className="button" to={root+'/'+pages[item.kind]+'?'+params}>{['prediction','export'].includes(item.kind)?'Open saved result':'Open result workspace'}</Link>
  }
  if (item.kind==='workflow') return <Link className="button" to={'/workspace/data/'+item.dataset_id+'/pipelines'}>Open visual workflow</Link>
  return null
}
