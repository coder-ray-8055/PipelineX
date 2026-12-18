import {useState} from 'react'
import {Link} from 'react-router-dom'
import BuilderCleaning from './BuilderCleaning'
import {useWorkflowOptions} from '../services/workflowOptions'
import {datasetRequest} from '../services/datasets'
import {chooseOptimization,workflowStageSource} from '../pages/pipelineOptions'
import {artifactLink} from '../pages/pipelineGraph'
import {requestId} from '../services/pipelines'

function Select({label,value,options,onChange,placeholder='Choose an option'}) {
  return <label className="data-field">{label}<select value={value ?? ''} onChange={event=>onChange(event.target.value)}>
    <option value="">{placeholder}</option>
    {options.map(([id,text])=><option key={id} value={id}>{text}</option>)}
  </select></label>
}

const models={dummy:'Simple benchmark',linear:'Linear model',forest:'Random forest'}
const derivations={date:'Extract date parts',log:'Log scale',bin:'Group into ranges',add:'Add',subtract:'Subtract',multiply:'Multiply',divide:'Divide'}

export default function WorkflowStageSettings({node,nodes,edges,run,datasetId,sheet,version,versions,update,attach}) {
  const {worksheet,artifacts}=workflowStageSource(nodes,edges,run,node.id,version)
  const {stage,config}=node
  const [offset,setOffset]=useState(0)
  const needsColumns=['prepare','clean','engineer'].includes(stage)
  const guidance=useWorkflowOptions(datasetId,worksheet,sheet,needsColumns ? 'preprocessing/recommendations' : null)
  const prepared=useWorkflowOptions(datasetId,worksheet,sheet,stage==='engineer' && artifacts.prepare ?
    'preprocessing/'+artifacts.prepare.id : null)
  const saved=useWorkflowOptions(datasetId,worksheet,sheet,stage==='prepare' ? 'preprocessing' : null)
  const baseline=artifacts.compare
  const model=artifacts.model
  const modelQuery=model && new URLSearchParams({auto_id:model.auto_id,
    ...(model.optimization_id ? {optimization_id:model.optimization_id} : {}),offset:String(offset)})
  const explanation=useWorkflowOptions(datasetId,worksheet,sheet,stage==='explain' && model ? 'explanations/options' : null,modelQuery)
  const tuning=useWorkflowOptions(datasetId,worksheet,sheet,stage==='optimize' && baseline ?
    'automl/'+baseline.id+'/optimization/options' : null)
  const [reports,setReports]=useState([])
  const reportScope=model && [worksheet,model.checksum,model.auto_id,model.optimization_id].join('/')
  const [loaded,setLoaded]=useState('')
  const [reportError,setReportError]=useState('')
  const columns=guidance.value?.columns ?? []
  const columnOptions=columns.map(column=>[column,column])
  const delivery=useWorkflowOptions(datasetId,worksheet,sheet,stage==='predict' ? 'predictions' : stage==='export' ? 'exports' : null)
  const batchPreviews=useWorkflowOptions(datasetId,worksheet,sheet,stage==='predict' ? 'predictions/batch/previews' : null)
  const matches=item=>model && item.selection.auto_id===model.auto_id && item.selection.optimization_id===model.optimization_id && item.selection.artifact===model.checksum

  if (stage==='predict' || stage==='export') return <>
    {!model ? <p>Run the connected fitted model stage to choose its saved results.</p> : <>
      <Link className="button" to={'/workspace/data/'+datasetId+'/versions/'+worksheet+'/'+(stage==='predict' ? 'predictions' : 'exports')+'?'+new URLSearchParams({
        ...Object.fromEntries(modelQuery),...(sheet===null ? {} : {sheet})})}>Open {stage==='predict' ? 'prediction' : 'export'} workspace</Link>
      {delivery.error && <p role="alert">{delivery.error}</p>}
      <Select label="Compatible saved result" value={node.artifact_id} placeholder="Generate a new result"
        options={(delivery.value ?? []).filter(matches).map(item=>[item.id,new Date(item.created_at).toLocaleString()])} onChange={attach}/>
      {!node.artifact_id && (stage==='predict' ? <>
        <Select label="Validated CSV preview" value={config.preview_id} options={(batchPreviews.value ?? []).filter(matches).map(item=>[
          item.id,item.count+' records · '+new Date(item.created_at).toLocaleString()])} onChange={id=>{
          const item=batchPreviews.value.find(entry=>entry.id===id)
          update(item ? {preview_id:item.id,preview_identity:item.preview_identity,schema_identity:item.schema_identity,
            request_id:requestId(),approved:false} : {},true)
        }}/>
        <label className="prep-check"><input type="checkbox" disabled={!config.preview_id} checked={Boolean(config.approved)}
          onChange={event=>update({approved:event.target.checked})}/>Approve the selected CSV preview</label>
      </> : <label className="prep-check"><input type="checkbox" checked={Boolean(config.approved)}
        onChange={event=>update({approved:event.target.checked,request_id:requestId()},true)}/>Confirm export of this fitted model</label>)}
    </>}
  </>

  if (stage==='clean') return <>
    <Select label="Saved cleaned worksheet" value={node.artifact_id} placeholder="Use a new approved preview"
      options={versions.filter(item=>item.parent===worksheet).map(item=>[item.id,'Saved worksheet · '+item.created_at])}
      onChange={attach}/>
    {!node.artifact_id && <BuilderCleaning key={worksheet ?? 'pending'} {...{datasetId,sheet}} version={worksheet}
      columns={columns} config={config} onChange={value=>update(value,true)}/>}
    {guidance.error && <p role="alert">{guidance.error}</p>}
  </>
  if (stage==='prepare') return <>
    <Select label="Saved preparation" value={node.artifact_id} placeholder="Set up a new preparation"
      options={(saved.value ?? []).map(item=>[item.id,(item.target ?? 'Preparation')+' · '+item.created_at])} onChange={attach}/>
    {!node.artifact_id && <fieldset><legend>Input columns</legend>
      {guidance.error && <p role="alert">{guidance.error}</p>}
      {!worksheet && <p>Run the connected cleaning stage to load its columns.</p>}
      {columns.filter(column=>column!==config.target).map(column=><label key={column} className="prep-check">
        <input type="checkbox" checked={Boolean(config.features?.some(item=>item.column===column))}
          onChange={event=>update({features:event.target.checked ? [...(config.features ?? []),{column}] :
            config.features.filter(item=>item.column!==column)})}/>{column}
      </label>)}
    </fieldset>}
  </>
  if (stage==='engineer' && !node.artifact_id) {
    const transformations=config.transformations ?? []
    const featureColumns=prepared.value?.spec?.features?.map(item=>item.column) ?? columns
    return <fieldset><legend>Feature transformations</legend>
      {transformations.map((item,index)=>{
        const modify=changes=>update({approved:false,transformations:transformations.map((entry,i)=>i===index ? {...entry,...changes} : entry)})
        const options=featureColumns.map(column=>[column,column])
        return <div className="clean-options" key={index}>
          <Select label="Method" value={item.method} options={Object.entries(derivations)} onChange={method=>modify({method})}/>
          <Select label="Source column" value={item.column} options={options} onChange={column=>modify({column})}/>
          {['add','subtract','multiply','divide'].includes(item.method) &&
            <Select label="Second column" value={item.other} options={options.filter(([name])=>name!==item.column)} onChange={other=>modify({other})}/>}
          {item.method==='date' && <>
            <Select label="Date format" value={item.date_format ?? 'iso'} onChange={date_format=>modify({date_format})}
              options={ [['iso','Year first (ISO)'],['dmy','Day first'],['mdy','Month first']] }/>
            {['year','month','day','weekday','quarter','weekend'].map(part=><label key={part} className="prep-check">
              <input type="checkbox" checked={(item.components ?? []).includes(part)}
                onChange={event=>modify({components:event.target.checked ? [...(item.components ?? []),part] :
                  item.components.filter(value=>value!==part)})}/>{part}</label>)}
          </>}
          {item.method==='bin' && <>
            <label className="data-field">Number of ranges<input type="number" min="2" max="20" value={item.bins ?? 5}
              onChange={event=>modify({bins:Number(event.target.value)})}/></label>
            <Select label="Range method" value={item.strategy ?? 'quantile'} onChange={strategy=>modify({strategy})}
              options={ [['uniform','Equal width'],['quantile','Similar record counts']] }/>
          </>}
          <button className="button" onClick={()=>update({approved:false,transformations:transformations.filter((_,i)=>i!==index)})}>Remove transformation</button>
        </div>
      })}
      <button className="button" disabled={transformations.length>=20} onClick={()=>update({
        approved:false,transformations:[...transformations,{method:'log',column:featureColumns[0] ?? ''}],
      })}>Add transformation</button>
      <label className="prep-check"><input type="checkbox" checked={Boolean(config.approved)}
        onChange={event=>update({approved:event.target.checked})}/>Approve these feature settings</label>
    </fieldset>
  }
  if (stage==='compare' && !node.artifact_id) return <fieldset><legend>Model candidates</legend>
    {Object.entries(models).map(([id,name])=><label key={id} className="prep-check">
      <input type="checkbox" checked={Boolean(config.candidates?.includes(id))}
        onChange={event=>update({candidates:event.target.checked ? [...(config.candidates ?? []),id] : config.candidates.filter(value=>value!==id)})}/>{name}</label>)}
    <label className="data-field">Validation folds<input type="number" min="2" max="5" value={config.folds ?? 3}
      onChange={event=>update({folds:Number(event.target.value)})}/></label>
  </fieldset>
  if (stage==='optimize' && !node.artifact_id) {
    const options=tuning.value?.candidates ?? []
    const selected=options.find(item=>item.id===config.candidate)
    return <fieldset><legend>Search settings</legend>
      {!baseline && <p>Run the connected model comparison to load its available search settings.</p>}
      {tuning.error && <p role="alert">{tuning.error}</p>}
      <Select label="Model to improve" value={selected?.id} options={options.map(item=>[item.id,item.name])}
        onChange={id=>{const option=options.find(item=>item.id===id); if (option) update(chooseOptimization(config,option),true)}}/>
      <Select label="Search method" value={config.strategy} options={ [['grid','Try every selected combination'],['random','Sample combinations']] }
        onChange={strategy=>{if (strategy) update({strategy,trials:strategy==='random' ? 2 : null})}}/>
      {Object.entries(selected?.space ?? {}).map(([key,values])=><fieldset key={key}><legend>{key}</legend>
        {values.map(value=><label key={JSON.stringify(value)} className="prep-check">
          <input type="checkbox" checked={(config.space?.[key] ?? []).includes(value)} onChange={event=>{
            const space={...config.space}
            const next=event.target.checked ? [...(space[key] ?? []),value] : space[key].filter(item=>item!==value)
            if (next.length) space[key]=next
            else delete space[key]
            update({space})
          }}/>{String(value)}</label>)}
      </fieldset>)}
      {config.strategy==='random' && <label className="data-field">Combinations to try<input type="number" min="1" max="12"
        value={config.trials ?? 2} onChange={event=>update({trials:Number(event.target.value)})}/></label>}
    </fieldset>
  }
  if (stage==='model') return <p>Choose the fitted baseline or optimized model by connecting its stage. The connection pins that fitted model for the report stages.</p>
  if (stage==='explain' && !node.artifact_id) {
    const metadata=explanation.value
    return <>
      {!model && <p>Run the connected fitted model stage to load its classes and original training records.</p>}
      {explanation.error && <p role="alert">{explanation.error}</p>}
      <Select label="Explanation type" value={config.scope} options={ [['global','What the model uses'],['local','Why this prediction?']] }
        onChange={scope=>{if (scope) update({scope,record:null})}}/>
      {metadata?.model.classes.length>0 && <Select label="Outcome to explain" value={config.selected_class}
        options={metadata.model.classes.map(item=>[item.id,item.name])} onChange={selected_class=>update({selected_class:selected_class || null})}/>}
      {config.scope==='local' && metadata && <>
        <Select label="Original training record" value={config.record} onChange={record=>update({record:record ? Number(record) : null})}
          options={metadata.records.map(record=>[record,'Record '+record])}/>
        <button className="button" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-25))}>Previous training records</button>
        <button className="button" disabled={offset+25>=metadata.total} onClick={()=>setOffset(offset+25)}>Next training records</button>
      </>}
    </>
  }
  if (stage==='evaluate') return <>
    {!model ? <p>Run the connected fitted model stage before selecting an evaluation.</p> : <>
      <Link className="button" to={artifactLink(datasetId,sheet,model)}>Open model evaluation</Link>
      <button className="button" onClick={async()=>{
        const query=new URLSearchParams({auto_id:model.auto_id,...(model.optimization_id ? {optimization_id:model.optimization_id} : {}),
          ...(sheet===null ? {} : {sheet})})
        try {
          setReportError('')
          setReports(await datasetRequest('/'+datasetId+'/pipelines/compatible-evaluations/'+worksheet+'?'+query))
          setLoaded(reportScope)
        } catch (error) {setReportError(error.message)}
      }}>Find compatible evaluation reports</button>
      {reportError && <p role="alert">{reportError}</p>}
      {loaded===reportScope && <Select label="Evaluation report" value={node.artifact_id}
        placeholder={reports.length ? 'Choose a report' : 'No compatible reports yet'}
        options={reports.map(report=>[report.id,report.target+' · '+new Date(report.created_at).toLocaleString()])} onChange={attach}/>}
    </>}
  </>
  return null
}
