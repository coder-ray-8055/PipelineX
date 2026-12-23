import useJobRunner from '../hooks/useJobRunner'
import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { datasetRequest } from '../services/datasets'
import { explanationRequest } from './explanationPlan'

const modelKey = item => item.auto_id+'/'+(item.optimization_id ?? '')
const fmt = value => typeof value==='number' ? Number(value.toPrecision(6)).toString() : 'Unavailable'
const units = {target_units:'Original target units',probability:'Probability',log_odds:'Log-odds',decision_score:'Decision score'}
const methods = {linear_shap:'Linear SHAP',tree_shap:'Tree SHAP',input_independent:'Input-independent reference model'}
const post = body => ({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})

function ContributionTable({ label, rows }) {
  return <div className="data-table" role="region" aria-label={label} tabIndex={0}><table>
    <thead><tr><th scope="col">Input</th><th scope="col">Input type</th><th scope="col">Original columns</th><th scope="col">Value</th></tr></thead>
    <tbody>{rows.map(row=><tr key={row.name}><th scope="row">{row.name}</th><td>{row.kind}</td>
      <td>{row.original_columns.join(', ')}</td><td>{String(row.value)}</td></tr>)}</tbody></table></div>
}

function ExplanationReport({ report }) {
  const local = report.selection.scope==='local'
  const rows = report.other===null ? report.leading : [...report.leading,{name:'Other inputs',value:report.other}]
  const maximum = Math.max(1e-30,...rows.map(row=>Math.abs(row.value)))
  return <section className="data-panel">
    <h2>{local ? 'Why this prediction?' : 'What the model uses'}</h2>
    <p>{methods[report.method]} · {units[report.units]}{report.class_name ? ' · '+report.class_name : ''}</p>
    <p>{report.selection.reference_records.length} reference records · {report.selection.explained_records.length} explained training records</p>
    {local && <dl className="data-facts">
      <div><dt>Original record</dt><dd>{report.selection.record}</dd></div>
      <div><dt>Reference output</dt><dd>{fmt(report.reference_output)}</dd></div>
      <div><dt>Reconstructed output</dt><dd>{fmt(report.reconstructed)}</dd></div>
      <div><dt>Fitted model output</dt><dd>{fmt(report.model_output)}</dd></div>
      {report.probability!==null && <div><dt>Predicted probability</dt><dd>{(100*report.probability).toFixed(2)}%</dd></div>}
    </dl>}
    {report.method==='input_independent' ? <p>This model gives the same output regardless of input values, so there are no feature contributions.</p> : <>
      <h3>{local ? 'Signed contributions' : 'Average contribution size'}</h3>
      <ul className="data-list" aria-label={local ? 'Signed contributions' : 'Ranked global importance'}>
        {rows.map(row=><li className="explanation-bar" key={row.name}>
          <span>{row.name}</span><span aria-hidden="true" className={row.value<0?'negative':undefined}
            style={{width:(100*Math.abs(row.value)/maximum)+'%'}}/><strong>{local && row.value>0 ? '+' : ''}{fmt(row.value)}</strong>
        </li>)}
      </ul>
      <details><summary>Exact grouped contributions</summary><ContributionTable label="Grouped contributions" rows={report.grouped}/></details>
      <details><summary>Transformed inputs and lineage</summary><ContributionTable label="Transformed contributions" rows={report.transformed}/></details>
      {report.transformed.some(row=>row.kind==='component') && <details><summary>PCA component loadings</summary>
        <p>Loadings describe how each component combines inputs. The SHAP contributions belong to the components.</p>
        {report.transformed.map(row=><details key={row.name}><summary>{row.name}</summary>
          <ul>{row.input_features.map((input,i)=><li key={input}>{input} · {String(row.loadings[i])}</li>)}</ul></details>)}
      </details>}
    </>}
    <details><summary>Method and limitations</summary>
      <p>The reference and explained records come from the original training set. Sampling is uniform without replacement.</p>
      <p>Global importance is the average absolute size of a contribution in the sample. Correlated features and the choice of reference can change how credit is assigned. Contributions describe model behavior and do not establish causes or held-out performance.</p>
      <p>Largest additivity difference before rounding: {String(report.max_additivity_error)}.</p>
    </details>
  </section>
}

export default function ExplainabilityWorkspace() {
  const {run:runJob}=useJobRunner()
  const {datasetId,versionId} = useParams()
  const [params] = useSearchParams()
  const sheet = params.get('sheet')
  const initial = (params.get('auto') ?? '')+'/'+(params.get('opt') ?? '')
  const endpoint = '/'+datasetId+'/versions/'+versionId+'/explanations'
  const path = (suffix='',query={}) => endpoint+suffix+'?'+new URLSearchParams({...query,...(sheet ? {sheet} : {})})
  const [models,setModels] = useState([])
  const [saved,setSaved] = useState([])
  const [chosen,setChosen] = useState(initial)
  const [scope,setScope] = useState('global')
  const [selected,setSelected] = useState('')
  const [record,setRecord] = useState('')
  const [page,setPage] = useState(null)
  const [busy,setBusy] = useState('Loading fitted models…')
  const [error,setError] = useState('')
  const [report,setReport] = useState(null)
  const [remove,setRemove] = useState(null)

  useEffect(()=>{
    const controller = new AbortController()
    const read = suffix=>datasetRequest(path(suffix),{signal:controller.signal})
    Promise.all([read('/options'),read('')]).then(([options,history])=>{
      if (controller.signal.aborted) return
      setModels(options.models); setSaved(history)
      setChosen(options.models.some(item=>modelKey(item)===initial) ? initial : '')
      if (params.get('result')) return read('/'+params.get('result')).then(report=>{if(!controller.signal.aborted)setReport(report)})
    }).catch(reason=>{if (!controller.signal.aborted) setError(reason.message)})
      .finally(()=>{if (!controller.signal.aborted) setBusy('')})
    return ()=>controller.abort()
  },[endpoint,sheet,initial,params.get('result')])

  const model = models.find(item=>modelKey(item)===chosen)
  const body = explanationRequest(model,scope,selected,record)
  async function action(message,operation) {
    setBusy(message); setError('')
    try { await operation() } catch (reason) { setError(reason.message) }
    finally { setBusy('') }
  }
  async function openRecords(item,offset=0) {
    setPage(await datasetRequest(path('/options',{auto_id:item.auto_id,
      ...(item.optimization_id ? {optimization_id:item.optimization_id} : {}),offset})))
  }
  function submit(event) {
    event.preventDefault()
    if (!body) return
    action('Computing and verifying contributions…',async()=>{
      setReport(await runJob(datasetId,versionId,sheet,{kind:'explanation',settings:body}))
      setSaved(await datasetRequest(path()))
    })
  }
  return <section className="workspace shell data-workspace overview prep-workspace automl">
    <p className="eyebrow">Explainable AI</p><h1>Understand this model.</h1>
    <p className="section-lead">See which inputs shape predictions on the original training records.</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {models.length ? <form className="data-panel" onSubmit={submit}>
      <h2>Choose what to explain</h2>
      <fieldset disabled={Boolean(busy)}>
        <label className="data-field">Fitted model<select value={chosen} onChange={event=>{
          const key=event.target.value
          setChosen(key);setSelected('');setRecord('');setPage(null)
          if (scope==='local' && key) action('Loading training records…',()=>openRecords(models.find(item=>modelKey(item)===key)))
        }}><option value="">Choose a fitted model</option>{models.map(item=>
          <option key={modelKey(item)} value={modelKey(item)}>{item.name} · {item.optimization_id?'Optimized':'Baseline'} · {item.target} · {new Date(item.created_at).toLocaleString()}</option>
        )}</select></label>
        <label className="data-field">Explanation type<select value={scope} onChange={event=>{
          setScope(event.target.value)
          if (event.target.value==='local' && model && !page) action('Loading training records…',()=>openRecords(model))
        }}><option value="global">What the model uses</option><option value="local">Why this prediction?</option></select></label>
        {model?.classes.length>0 && <label className="data-field">Answer category<select value={selected} onChange={event=>setSelected(event.target.value)}>
          <option value="">Choose a category</option>{model.classes.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>}
        {scope==='local' && page && <><label className="data-field">Original training record<select value={record}
          onChange={event=>setRecord(event.target.value)}><option value="">Choose a record</option>
          {page.records.map(id=><option key={id} value={id}>{id}</option>)}</select></label>
          <div className="clean-inline"><button type="button" className="button" disabled={page.offset===0}
            onClick={()=>{setRecord('');action('Loading training records…',()=>openRecords(model,page.offset-25))}}>Previous records</button>
            <button type="button" className="button" disabled={page.offset+page.records.length>=page.total}
              onClick={()=>{setRecord('');action('Loading training records…',()=>openRecords(model,page.offset+25))}}>Next records</button></div></>}
      </fieldset>
      <button className="button primary" disabled={Boolean(busy)||!body}>Generate explanation</button>
    </form> : !busy && <p>No eligible fitted model. Create a fresh fitted model with training provenance.</p>}
    {report && <ExplanationReport report={report}/>}
    <section className="data-panel"><h2>Saved explanations</h2>
      {!saved.length && !busy && <p>No explanations saved for this worksheet version.</p>}
      <ul className="data-list">{saved.map(item=><li key={item.id}>
        <div className="clean-inline"><button className="button" disabled={Boolean(busy)} onClick={()=>action('Opening explanation…',async()=>
          setReport(await datasetRequest(path('/'+item.id))))}>{item.scope==='local' ? 'Record '+item.record : 'Global explanation'}
          {item.class_name ? ' · '+item.class_name : ''} · {new Date(item.created_at).toLocaleString()}</button>
          <button className="button" disabled={Boolean(busy)} onClick={()=>setRemove(item.id)}>Remove explanation</button></div>
        {remove===item.id && <div className="clean-inline"><p>Remove this explanation report?</p>
          <button className="button" onClick={()=>setRemove(null)}>Keep report</button>
          <button className="button" disabled={Boolean(busy)} onClick={()=>action('Removing explanation…',async()=>{
            await datasetRequest(path('/'+item.id),{method:'DELETE'})
            setSaved(rows=>rows.filter(row=>row.id!==item.id));setRemove(null)
            if (report?.id===item.id) setReport(null)
          })}>Confirm removal</button></div>}
      </li>)}</ul>
    </section>
  </section>
}
