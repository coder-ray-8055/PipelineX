import {useEffect,useRef,useState} from 'react'
import {Link,useParams,useSearchParams} from 'react-router-dom'
import {Send} from 'lucide-react'
import {apiRequest} from '../services/api'
import {assistantStatus,conversationList,conversationGet,conversationCreate,conversationRemove,suggestions,ask,datasetContext,canStartConversation} from '../services/assistant'

function Evidence({fact,conversation}) {
  const ctx=conversation.context, root='/workspace/data/'+ctx.dataset_id+'/versions/'+ctx.version_id
  const query=new URLSearchParams(ctx.sheet?{sheet:ctx.sheet}:{})
  const pages={profile:ctx.version_id.startsWith('original-')?'/workspace/data?project='+conversation.project_id+'&dataset='+ctx.dataset_id:'/workspace/data/'+ctx.dataset_id+'/improve?version='+ctx.version_id,eda:'/workspace/data/'+ctx.dataset_id+'/explore?version='+ctx.version_id,preparation:'/workspace/data/'+ctx.dataset_id+'/prepare?version='+ctx.version_id,features:root+'/features',automl:root+'/automl?run='+fact.source_id,evaluation:root+'/evaluations',explanation:root+'/explanations'}
  const path=pages[fact.source_kind]
  return <article className="assistant-evidence"><strong>{fact.title}</strong>{fact.value!==null&&<div className="evidence-number">{Number(fact.value).toLocaleString(undefined,{maximumFractionDigits:5})} <small>{fact.unit}</small></div>}<p>{fact.explanation}</p><p className="muted">{fact.limitation}</p>{path&&<Link to={path+(query.size?(path.includes('?')?'&':'?')+query:'')}>Review source result</Link>}</article>
}
function Answer({answer,conversation}){return <div className="assistant-answer"><span className="assistant-mode">{answer.mode==='provider_assisted'?'Provider-assisted organization':'Local evidence guidance'}</span>{answer.historical&&<p className="notice">Historical worksheet version.</p>}<p>{answer.text}</p>{answer.provider_notice&&<p className="notice">{answer.provider_notice}</p>}<div className="assistant-evidence-grid">{answer.evidence.map(fact=><Evidence key={fact.id} fact={fact} conversation={conversation}/>)}</div></div>}

export function AssistantWorkspace({embedded=false,initialDataset,initialVersion,initialSheet}) {
  const {projectId}=useParams(),[params]=useSearchParams()
  const [project,setProject]=useState(projectId||null),[datasets,setDatasets]=useState([]),[dataset,setDataset]=useState(initialDataset||params.get('dataset')||''),[version,setVersion]=useState(initialVersion||params.get('version')||''),[sheet,setSheet]=useState(initialSheet||params.get('sheet')||''),[versions,setVersions]=useState([])
  const [conversations,setConversations]=useState([]),[current,setCurrent]=useState(null),[questions,setQuestions]=useState([]),[provider,setProvider]=useState(null),[consent,setConsent]=useState(false),[text,setText]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('')
  const request=useRef(null)
  useEffect(()=>{
    const controller=new AbortController()
    assistantStatus(controller.signal).then(setProvider).catch(e=>{if(e.name!=='AbortError')setError(e.message)})
    return()=>controller.abort()
  },[])
  useEffect(()=>{
    if(!dataset||project)return
    const controller=new AbortController()
    datasetContext(dataset,version,sheet,controller.signal).then(result=>{
      if(!controller.signal.aborted){setProject(result.project_id);setVersion(result.context.version_id);setSheet(result.context.sheet||'')}
    }).catch(e=>{if(e.name!=='AbortError'&&!controller.signal.aborted)setError(e.message)})
    return()=>controller.abort()
  },[dataset,project,version,sheet])
  useEffect(()=>{
    if(!project)return
    const controller=new AbortController()
    Promise.all([apiRequest('/api/projects/'+project+'/datasets',{signal:controller.signal}),conversationList(project,controller.signal)])
      .then(([items,history])=>{if(!controller.signal.aborted){setDatasets(items);setConversations(history);setDataset(old=>old||items[0]?.id||'')}})
      .catch(e=>{if(e.name!=='AbortError'&&!controller.signal.aborted)setError(e.message)})
    return()=>controller.abort()
  },[project])
  useEffect(()=>{
    if(!dataset)return
    const entry=datasets.find(item=>item.id===dataset)
    if(!entry||entry.sheets?.length>0&&!sheet)return
    const controller=new AbortController()
    apiRequest('/api/datasets/'+dataset+'/versions?'+new URLSearchParams(sheet?{sheet}:{}),{signal:controller.signal})
      .then(value=>{if(!controller.signal.aborted){setVersions(value.versions);setVersion(old=>value.versions.some(row=>row.id===old)?old:value.active)}})
      .catch(e=>{if(e.name!=='AbortError'&&!controller.signal.aborted)setError(e.message)})
    return()=>controller.abort()
  },[dataset,sheet,datasets])
  async function refresh(id){const [item,next]=await Promise.all([conversationGet(id),suggestions(id)]);setCurrent(item);setQuestions(next);setConsent(false)}
  async function perform(operation){setBusy(true);setError('');try{await operation()}catch(e){setError(e.message)}finally{setBusy(false)}}
  async function start(){const item=await conversationCreate(project,{dataset_id:dataset,version_id:version||null,sheet:sheet||null});await refresh(item.id);setConversations(await conversationList(project))}
  async function send(question){if(!question.trim()||busy)return;const message=question.trim();await perform(async()=>{const item=request.current?.text===message&&request.current?.id===current.id?request.current:{text:message,id:current.id,key:crypto.randomUUID().replaceAll('-','')};request.current=item;const answer=await ask(current.id,message,consent,item.key);setCurrent(old=>({...old,messages:[...old.messages,{id:item.key,text:message,answer,status:'complete'}]}));request.current=null;setText('');setConsent(false)})}
  const selected=datasets.find(row=>row.id===dataset)
  return <section className={embedded?'assistant-panel-content':'shell workspace assistant-workspace'}>{!embedded&&<><p className="eyebrow">Data assistant</p><h1>Ask about your data.</h1><p className="section-lead">Get explanations based on your saved analysis and model results.</p></>}{error&&<p className="error" role="alert">{error}</p>}
    {project&&!embedded&&<Link to={'/projects/'+project}>Back to project</Link>}
    {!project&&!dataset?<p>Choose a project before opening the assistant. <Link to="/projects">My projects</Link></p>:<>
    <div className="assistant-context data-panel"><label className="data-field">Spreadsheet<select value={dataset} disabled={busy} onChange={e=>{if(e.target.value===dataset)return;setDataset(e.target.value);setSheet('');setVersion('');setCurrent(null);setVersions([])}}><option value="">Choose spreadsheet</option>{datasets.map(item=><option key={item.id} value={item.id}>{item.filename}</option>)}</select></label>{!!selected?.sheets?.length&&<label className="data-field">Worksheet<select value={sheet} disabled={busy} onChange={e=>{if(e.target.value===sheet)return;setSheet(e.target.value);setVersion('');setCurrent(null)}}><option value="">Choose worksheet</option>{selected.sheets.map(name=><option key={name}>{name}</option>)}</select></label>}
      <label className="data-field">Worksheet version<select disabled={busy} value={version} onChange={e=>{setVersion(e.target.value);setCurrent(null)}}><option value="">Active version</option>{versions.map(item=><option value={item.id} key={item.id}>{item.id.startsWith('original')?'Original worksheet':`Saved version ${item.id.slice(0,8)}`}{item.active?' · Active':''}</option>)}</select></label>
      <button className="button primary" disabled={busy||!canStartConversation(project,dataset,selected?.sheets,sheet)} onClick={()=>perform(start)}>New conversation</button></div>
    {conversations.length>0&&<details className="data-panel"><summary>Conversation history</summary>{conversations.map(item=><div className="project-row" key={item.id}><button className="button" disabled={busy} onClick={()=>perform(()=>refresh(item.id))}>{item.context.filename} · {new Date(item.created_at).toLocaleString()}</button><button className="button" disabled={busy} onClick={()=>{if(window.confirm('Delete this conversation?'))perform(async()=>{await conversationRemove(item.id);if(current?.id===item.id)setCurrent(null);setConversations(await conversationList(project))})}}>Remove</button></div>)}</details>}
    {current&&<div className="assistant-conversation"><p className="notice">Discussing {current.context.filename} · {current.context.sheet||'Default worksheet'} · {current.context.version_id}</p><div className="assistant-suggestions">{questions.map(question=><button key={question} className="button" disabled={busy} onClick={()=>send(question)}>{question}</button>)}</div>
      <div className="assistant-messages" aria-live="polite">{current.messages.map(message=><div key={message.id}><p className="assistant-question">{message.text}</p>{message.answer?<Answer answer={message.answer} conversation={current}/>:<p>{message.status==='interrupted'?'This response was interrupted.':'Waiting for response.'}</p>}</div>)}</div>
      <form className="data-panel assistant-composer" onSubmit={e=>{e.preventDefault();send(text)}}><label className="data-field">Ask a question<textarea maxLength={2000} rows={3} value={text} disabled={busy} onChange={e=>setText(e.target.value)} placeholder="What do these findings mean?"/></label><p>{provider?.external_available?'Optional external organization is available.':'Local evidence guidance is available without an API key.'}</p>{provider?.external_available&&<label className="prep-check"><input type="checkbox" checked={consent} disabled={busy} onChange={e=>setConsent(e.target.checked)}/> Allow external provider to organize anonymized evidence identifiers for this question.</label>}<button className="button primary" disabled={busy||!text.trim()}>{busy?'Preparing response…':<>Send <Send size={16}/></>}</button></form></div>}
    </>}{busy&&<p role="status" className="notice">Working on your request…</p>}</section>
}
