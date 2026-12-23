import useJobRunner from '../hooks/useJobRunner'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts'
import { datasetRequest } from '../services/datasets'
import { evaluationSelection, metricValue } from './evaluationPlan'
import { explanationLink } from './explanationPlan'

const names = {
  accuracy:'Accuracy', balanced_accuracy:'Balanced accuracy', macro_precision:'Macro precision',
  macro_recall:'Macro recall', macro_f1:'Macro F1', weighted_precision:'Weighted precision',
  weighted_recall:'Weighted recall', weighted_f1:'Weighted F1', roc_auc:'ROC AUC',
  average_precision:'Average precision', log_loss:'Log loss', mae:'Average absolute error (MAE)',
  mse:'Mean squared error', rmse:'Root mean squared error', median_absolute_error:'Median absolute error', r2:'R²',
}
const post = body => ({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
const modelKey = item => item.auto_id + '/' + (item.optimization_id ?? '')

function Chart({ kind, points, x, y, xLabel, yLabel }) {
  const container = {width:'100%',height:260,minWidth:0,initialDimension:{width:420,height:260}}
  const xAxis = <XAxis dataKey={x} type={kind==='bars'?'category':'number'}
    label={{value:xLabel,position:'insideBottom',offset:-8}}/>
  const yAxis = <YAxis dataKey={y} type="number" label={{value:yLabel,angle:-90,position:'insideLeft'}}/>
  const shared = <><CartesianGrid stroke="#252830"/>{xAxis}{yAxis}
    <Tooltip contentStyle={{background:'#17191f',borderColor:'#252830'}}/></>
  const margin = {top:10,right:12,bottom:20,left:8}
  return <div className="evaluation-plot"><ResponsiveContainer {...container}>
    {kind==='scatter' ? <ScatterChart margin={margin}><CartesianGrid stroke="#252830"/>{xAxis}{yAxis}<Tooltip/>
      <Scatter data={points} fill="#a5a7ff" isAnimationActive={false}/></ScatterChart> :
      kind==='bars' ? <BarChart data={points} margin={margin}>{shared}<Bar dataKey={y} fill="#888bfa" isAnimationActive={false}/></BarChart> :
        <LineChart data={points} margin={margin}>{shared}<Line dataKey={y} stroke="#a5a7ff" dot={false} isAnimationActive={false}/></LineChart>}
  </ResponsiveContainer></div>
}

function DataTable({ name, headers, rows }) {
  return <div className="data-table" role="region" aria-label={name} tabIndex={0}><table>
    <thead><tr>{headers.map((header,index)=><th scope="col" key={index}>{header}</th>)}</tr></thead>
    <tbody>{rows.map((row,index)=><tr key={index}>{row.map((value,i)=>i===0
      ? <th scope="row" key={i}>{value}</th> : <td key={i}>{value}</td>)}</tr>)}</tbody>
  </table></div>
}

function Results({ report, page, pageOffset }) {
  const category = report.task === 'classification'
  const format = (name,value) => metricValue(value,category && name!=='log_loss')
  const byClass = Object.fromEntries((report.per_class ?? []).map(item=>[item.label,item.name]))
  const primary = category ? 'balanced_accuracy' : 'mae'
  const show = value => category ? byClass[value] ?? value : metricValue(value)
  return <section className="data-panel evaluation-results">
    <h2>Held-out results</h2>
    <Link className="button" to={explanationLink(report.selected.scope.dataset_id,report.selected.scope.version_id,
      report.selected.scope.sheet,report.selected.auto_id,report.selected.optimization_id)}>Understand this model using training records</Link>
    <p>{report.target} · {report.records} original records · {report.exploratory ? 'Exploratory · Reused holdout' : 'First recorded PipelineX evaluation'}</p>
    {report.exploratory && <p className="notice">Previously evaluated records overlap this holdout. Using these results to choose a model can invalidate its independence.</p>}
    <dl className="data-facts">
      <div><dt>Development cross-validation</dt><dd>{format(primary,report.development_score)}</dd></div>
      <div><dt>Held-out {names[primary]}</dt><dd>{format(primary,report.metrics[primary])}</dd></div>
      <div><dt>Generalization gap</dt><dd>{report.gap===null ? 'Unavailable' : category
        ? (report.gap*100).toFixed(2)+' percentage points' : metricValue(report.gap)+' target units'}</dd></div>
    </dl>
    <p>Positive gaps indicate worse performance on this holdout. Development scores were used to select settings.</p>
    {report.warnings.map(warning=><p className="notice" key={warning}>{warning}</p>)}
    <dl className="data-facts">{Object.entries(report.metrics).map(([name,value])=>
      <div key={name}><dt>{names[name] ?? name}</dt><dd>{format(name,value)}</dd></div>)}</dl>
    {category ? <>
      <h3>Confusion matrix</h3><p>Rows are actual answers. Columns are model predictions.</p>
      <DataTable name="Confusion matrix" headers={['Actual / predicted',...report.classes.map(show)]}
        rows={report.confusion.map((row,i)=>[show(report.classes[i]),...row])}/>
      <h3>Results by category</h3>
      <DataTable name="Results by category" headers={['Category','Records','Precision','Recall','F1']}
        rows={report.per_class.map(item=>[item.name,item.support,...['precision','recall','f1'].map(key=>metricValue(item[key],true))])}/>
      {report.curves.map((curve,index)=><details key={curve.label} open={index===0 ? true : undefined}>
        <summary>Probability curves · {curve.name}</summary>
        <p>ROC AUC {metricValue(curve.roc_auc,true)} · Average precision {metricValue(curve.average_precision,true)}</p>
        {(curve.roc.sampled || curve.pr.sampled) && <p>Charts show sampled points. Scores use every eligible record.</p>}
        <Chart kind="line" points={curve.roc.points} x="x" y="y" xLabel="False positive rate" yLabel="True positive rate"/>
        <Chart kind="line" points={curve.pr.points} x="x" y="y" xLabel="Recall" yLabel="Precision"/>
      </details>)}
    </> : <>
      <h3>Actual versus predicted</h3>
      {report.scatter_sampled && <p>Scatter charts show up to 1,000 records. All records contribute to the scores.</p>}
      <Chart kind="scatter" points={report.scatter} x="actual" y="predicted" xLabel="Actual" yLabel="Predicted"/>
      <h3>Residuals versus predicted</h3><p>Residuals are actual values minus predictions.</p>
      <Chart kind="scatter" points={report.scatter} x="predicted" y="residual" xLabel="Predicted" yLabel="Residual"/>
      <p>Mean residual {metricValue(report.residual_statistics.mean)} · Spread {metricValue(report.residual_statistics.stddev)}</p>
      {[['Residual distribution',report.residual_distribution],['Absolute error distribution',report.error_distribution]].map(([title,values])=>
        <details key={title}><summary>{title}</summary><Chart kind="bars" x="interval" y="count" xLabel="Range start" yLabel="Records"
          points={values.map(bin=>({...bin,interval:metricValue(bin.from)}))}/></details>)}
    </>}
    <details><summary>Model and holdout provenance</summary>
      <p>Worksheet version {report.selected.scope.version_id} · Preparation {report.preparation_id}</p>
      <p>Artifact {report.selected.artifact} · Holdout fingerprint {report.selected.holdout}</p>
      <p>{report.previous_exposures} earlier evaluations overlap these records.</p>
    </details>
    <h3>Held-out predictions</h3>
    {page && <><DataTable name="Held-out predictions" headers={['Original record','Actual','Predicted']}
      rows={page.rows.map(row=>[row.record,show(row.actual),show(row.predicted)])}/>
      <div className="clean-inline"><button className="button" disabled={page.offset===0}
        onClick={()=>pageOffset(Math.max(0,page.offset-25))}>Previous records</button>
        <p>{page.offset+1}–{page.offset+page.rows.length} of {page.total}</p>
        <button className="button" disabled={page.offset+page.rows.length>=page.total}
          onClick={()=>pageOffset(page.offset+25)}>Next records</button></div></>}
  </section>
}

export default function EvaluationWorkspace() {
  const {run:runJob}=useJobRunner()
  const {datasetId,versionId} = useParams()
  const [params] = useSearchParams()
  const sheet = params.get('sheet')
  const initial = (params.get('auto') ?? '')+'/'+(params.get('opt') ?? '')
  const endpoint = '/'+datasetId+'/versions/'+versionId+'/evaluations'
  const path = (suffix='', extra={}) => endpoint+suffix+'?'+new URLSearchParams({...extra,...(sheet ? {sheet} : {})})
  const [models,setModels] = useState([])
  const [saved,setSaved] = useState([])
  const [chosen,setChosen] = useState(initial)
  const [positive,setPositive] = useState('')
  const [confirmed,setConfirmed] = useState(false)
  const [reuse,setReuse] = useState(false)
  const [busy,setBusy] = useState('Loading fitted models…')
  const [error,setError] = useState('')
  const [report,setReport] = useState(null)
  const [page,setPage] = useState(null)
  const [remove,setRemove] = useState(null)

  useEffect(()=>{
    const controller = new AbortController()
    const read = suffix => datasetRequest(path(suffix),{signal:controller.signal})
    Promise.all([read('/options'),read('')]).then(([options,history])=>{
      if (controller.signal.aborted) return
      setModels(options); setSaved(history); setChosen(options.some(item=>modelKey(item)===initial) ? initial : '')
      if (params.get('result')) return read('/'+params.get('result')).then(async next=>{const page=await read('/'+next.id+'/predictions');if(!controller.signal.aborted){setReport(next);setPage(page)}})
    }).catch(reason=>{if (!controller.signal.aborted) setError(reason.message)})
      .finally(()=>{if (!controller.signal.aborted) setBusy('')})
    return ()=>controller.abort()
  },[endpoint,sheet,initial,params.get('result')])

  const model = models.find(item=>modelKey(item)===chosen)
  const selection = evaluationSelection(model,positive,confirmed,reuse)
  async function action(message,operation) {
    setBusy(message); setError('')
    try { await operation() } catch (reason) { setError(reason.message) }
    finally { setBusy('') }
  }
  async function open(next) {
    setPage(null); setReport(next)
    setPage(await datasetRequest(path('/'+next.id+'/predictions')))
  }
  function submit(event) {
    event.preventDefault()
    if (!selection) return
    action('Checking the fitted model and evaluating held-out records…',async()=>{
      const confirmation = await datasetRequest(path('/confirmations'),post(selection))
      const result = await runJob(datasetId,versionId,sheet,{kind:'evaluation',settings:confirmation})
      setSaved(await datasetRequest(path())); setModels(await datasetRequest(path('/options')))
      setConfirmed(false); setReuse(false)
      await open(result)
    })
  }
  return <section className="workspace shell data-workspace overview prep-workspace automl">
    <p className="eyebrow">Model evaluation</p><h1>Check your model on held-out records.</h1>
    <p className="section-lead">Choose your final fitted model before revealing results. Using the holdout to choose between models can compromise the check.</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {models.length ? <form className="data-panel" onSubmit={submit}><h2>Confirm the final model</h2>
      <fieldset disabled={Boolean(busy)}>
        <label className="data-field">Fitted model<select value={chosen} onChange={event=>{
          setChosen(event.target.value); setPositive(''); setConfirmed(false); setReuse(false)
        }}><option value="">Choose a model</option>{models.map(item=><option key={modelKey(item)} value={modelKey(item)}>
          {item.name} · {item.optimization_id ? 'Optimized' : 'Baseline'} · {new Date(item.created_at).toLocaleString()}
        </option>)}</select></label>
        {model && <p>{model.target} · {model.records} held-out records · {model.previous_exposures} overlapping evaluations</p>}
        {model?.classes.length===2 && <label className="data-field">Positive class<select value={positive} onChange={event=>{
          setPositive(event.target.value); setConfirmed(false)
        }}><option value="">Choose the outcome of interest</option>{model.classes.map(item=>
          <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
        <label className="prep-check"><input type="checkbox" checked={confirmed} onChange={event=>setConfirmed(event.target.checked)}/>I confirm this is my final model for this evaluation.</label>
        {model?.previous_exposures>0 && <label className="prep-check"><input type="checkbox" checked={reuse}
          onChange={event=>setReuse(event.target.checked)}/>I understand this repeat use is exploratory.</label>}
      </fieldset>
      <button className="button primary" disabled={Boolean(busy)||!selection}>Evaluate held-out records</button>
    </form> : !busy && <p>No eligible fitted model. Create a fresh preparation and fitted model with evaluation provenance.</p>}
    {model && <div className="clean-inline"><Link className="button" to={'/workspace/data/'+datasetId+'/versions/'+versionId+'/predictions?'+new URLSearchParams({auto:model.auto_id,opt:model.optimization_id ?? '',...(sheet ? {sheet} : {})})}>Make predictions</Link>
      <Link className="button" to={'/workspace/data/'+datasetId+'/versions/'+versionId+'/exports?'+new URLSearchParams({auto:model.auto_id,opt:model.optimization_id ?? '',...(sheet ? {sheet} : {})})}>Download trained model</Link></div>}
    {report && <Results report={report} page={page} pageOffset={offset=>action('Loading predictions…',async()=>
      setPage(await datasetRequest(path('/'+report.id+'/predictions',{offset}))))}/>}
    <section className="data-panel"><h2>Saved evaluations</h2>
      {!busy && !saved.length && <p>No reports saved for this worksheet version.</p>}
      <ul className="data-list">{saved.map(item=><li key={item.id}><div className="clean-inline">
        <button className="button" disabled={Boolean(busy)} onClick={()=>action('Opening evaluation…',async()=>
          open(await datasetRequest(path('/'+item.id))))}>{item.target} · {new Date(item.created_at).toLocaleString()}</button>
        <button className="button" disabled={Boolean(busy)} onClick={()=>setRemove(item.id)}>Remove report</button></div>
        {remove===item.id && <div className="clean-inline"><p>Remove this report? The holdout exposure history stays recorded.</p>
          <button className="button" onClick={()=>setRemove(null)}>Keep report</button>
          <button className="button" disabled={Boolean(busy)} onClick={()=>action('Removing report…',async()=>{
            await datasetRequest(path('/'+item.id),{method:'DELETE'}); setSaved(items=>items.filter(row=>row.id!==item.id))
            if (report?.id===item.id) {setReport(null);setPage(null)}
            setRemove(null)
          })}>Confirm removal</button></div>}
      </li>)}</ul>
    </section>
  </section>
}
