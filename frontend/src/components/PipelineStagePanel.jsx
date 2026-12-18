import {useState} from 'react'
import {defaults,labels} from '../pages/pipelineGraph'
import WorkflowStageSettings from './WorkflowStageSettings'

export default function PipelineStagePanel({node,nodes,edges,onUpdate,onConnect,onDisconnect,onRemove,...context}) {
  const [settings,setSettings] = useState(JSON.stringify(node.config,null,2))
  const [parent,setParent] = useState('')
  const [error,setError] = useState('')
  function update(changes,replace=false) {
    const config=replace ? changes : {...node.config,...changes}
    setSettings(JSON.stringify(config,null,2))
    onUpdate({config})
  }
  function updatePreparation(changes) {
    const config={...node.config,...changes}
    setSettings(JSON.stringify(config,null,2))
    onUpdate({config})
  }
  if (node.stage==='source') return <section className="data-panel"><h2>Worksheet</h2><p>The workflow starts from its pinned worksheet version.</p></section>
  return <section className="data-panel">
    <h2>{labels[node.stage]}</h2>
    <label className="data-field">Connect input from<select value={parent} onChange={e=>setParent(e.target.value)}>
      <option value="">Choose a stage</option>{nodes.filter(item=>item.id!==node.id).map(item=>
        <option key={item.id} value={item.id}>{labels[item.stage]} · {item.id}</option>)}</select></label>
    <button className="button" disabled={!parent} onClick={()=>onConnect(parent,node.id)}>Connect input</button>
    <ul className="data-list">{edges.filter(edge=>edge.target===node.id).map(edge=><li key={edge.source}>
      {labels[nodes.find(item=>item.id===edge.source)?.stage]} <button className="button"
        onClick={()=>onDisconnect(edge.source,node.id)}>Disconnect</button></li>)}</ul>
    {!['profile','model','evaluate','predict','export'].includes(node.stage) && <details><summary>Advanced artifact reference</summary><label className="data-field">Saved artifact ID
      <input value={node.artifact_id ?? ''} onChange={e=>onUpdate({artifact_id:e.target.value.trim() || null,
        ...(e.target.value.trim() ? {config:{}} : {})})}/></label></details>}
    {node.stage==='evaluate' && <p>Confirm the held-out evaluation in the model workspace, then attach the saved report here.</p>}
    {node.stage==='clean' && <p>Attach a saved cleaned version or use a current approved cleaning preview from the cleaning workspace.</p>}
    {node.stage==='prepare' && !node.artifact_id && <>
      <label className="data-field">Worksheet mode<select value={node.config.mode ?? 'raw'}
        onChange={event=>updatePreparation({mode:event.target.value})}>
        <option value="raw">Original data</option><option value="clean">Cleaned data</option>
        <option value="custom">Custom workflow</option>
      </select></label>
      <label className="data-field">Prediction type<select value={node.config.task}
        onChange={event=>updatePreparation({task:event.target.value,confirmed:false})}>
        <option value="regression">Predict a number</option><option value="classification">Predict a category</option>
      </select></label>
      <label className="data-field">What do you want to predict?<input value={node.config.target ?? ''}
        onChange={event=>updatePreparation({target:event.target.value,confirmed:false})}/></label>
      <label className="prep-check"><input type="checkbox" checked={Boolean(node.config.confirmed)}
        onChange={event=>updatePreparation({confirmed:event.target.checked})}/>Confirm this prediction goal</label>
      <p>Choose the input columns in stage settings or attach a preparation saved in the prediction workspace.</p>
    </>}
    <WorkflowStageSettings {...{node,nodes,edges,...context,update}} attach={artifact_id=>{
      const config=artifact_id ? {} : (defaults[node.stage] ?? {})
      setSettings(JSON.stringify(config,null,2))
      onUpdate({artifact_id:artifact_id || null,config})
    }}/>
    {!node.artifact_id && !['profile','model','evaluate','predict','export'].includes(node.stage) && <details>
      <summary>Advanced stage settings</summary>
      <label className="data-field">Configuration JSON<textarea rows={9} value={settings} onChange={e=>setSettings(e.target.value)}/></label>
      <button className="button" onClick={()=>{
        try {
          const value=JSON.parse(settings)
          if (!value || Array.isArray(value) || typeof value!=='object') throw new Error()
          onUpdate({config:value});setError('')
        } catch {setError('Enter a JSON object before applying settings.')}
      }}>Apply settings</button>
      {error && <p className="error" role="alert">{error}</p>}
    </details>}
    {['profile','clean','explore','engineer','optimize','evaluate','explain','predict','export'].includes(node.stage) &&
      <label className="prep-check"><input type="checkbox" checked={node.skip} onChange={e=>onUpdate({skip:e.target.checked})}/>Skip this stage</label>}
    <button className="button" onClick={onRemove}>Remove stage</button>
  </section>
}
