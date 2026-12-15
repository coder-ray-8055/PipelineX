import { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { datasetRequest } from '../services/datasets'
import { edit, interaction, methodNames, parts, requestBody, step } from './featurePlan'

const initial = { steps: [], excluded: [], variance: '', correlation: '', method: 'none', count: '2',
  pca: 'none', components: '2', share: '90', approved: false, allowRisky: false }
const post = body => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const fmt = value => value == null ? 'Unavailable' : typeof value === 'number' ? Number(value.toPrecision(5)).toString() : String(value)
const choices = names => [['','Choose a column'], ...names.map(name => [name,name])]

function Select({ label, value, onChange, options }) {
  return <label className="data-field">{label}<select value={value} onChange={event => onChange(event.target.value)}>
    {options.map(([id, name]) => <option value={id} key={id}>{name}</option>)}</select></label>
}

function Numeric({ label, value, onChange, min, max, step = '1', required = false }) {
  return <label className="data-field">{label}<input type="number" value={value} required={required}
    min={min} max={max} step={step} onChange={event => onChange(event.target.value)}/></label>
}

function Rows({ title, data }) {
  return <details><summary>{title}</summary>
    <div className="data-table" role="region" aria-label={title} tabIndex={0}><table><thead><tr>
      <th scope="col">Record</th>{data.columns.map(name => <th scope="col" key={name}>{name}</th>)}
    </tr></thead><tbody>{data.rows.map((values,i) => <tr key={data.records[i]}><th scope="row">{data.records[i]}</th>
      {values.map((value,j) => <td key={j}>{fmt(value)}</td>)}</tr>)}</tbody></table></div>
  </details>
}

function Results({ result, heading }) {
  return <section className="data-panel" aria-labelledby="engineered-preview-heading">
    <h2 ref={heading} tabIndex={-1} id="engineered-preview-heading">Your engineered inputs</h2>
    <Link className="button" to={'/workspace/data/'+result.dataset_id+'/versions/'+result.version_id+'/automl?'+new URLSearchParams({preparation:result.preparation_id,feature:result.id,...(result.sheet?{sheet:result.sheet}:{})})}>Build a model</Link>
    <dl className="data-facts">{[['Before',result.before_count],['After preparation',result.prepared_count],
      ['After selection',result.selected_count],['Final inputs',result.final_count]].map(([label,count]) =>
      <div key={label}><dt>{label}</dt><dd>{count}</dd></div>)}</dl>
    <p>Training: {result.split.train_rows} records. Held out: {result.split.test_rows} records.</p>
    <ul className="data-list">{result.warnings.map(item => <li key={item}>{item}</li>)}</ul>
    <details><summary>Why inputs were kept or removed</summary>
      <div className="data-table" tabIndex={0} role="region" aria-label="Input selection"><table><thead><tr>
        <th scope="col">Input</th><th scope="col">Decision</th><th scope="col">Training score</th>
      </tr></thead><tbody>{result.selection.map(item => <tr key={item.name}><th scope="row">{item.name}</th>
        <td>{item.reason}</td><td>{item.method ? fmt(item.score) + ' · ' + item.method.replaceAll('_',' ') : 'Not scored'}</td></tr>)}</tbody></table></div>
    </details>
    {result.correlations.length > 0 && <details><summary>Inputs removed because they moved together</summary><ul className="data-list">
      {result.correlations.map(item => <li key={item.removed}>{item.removed} moved with {item.kept} ({fmt(item.value)}).</li>)}</ul></details>}
    {result.pca && <section className="data-panel"><h3>How much variation each combined input keeps</h3>
      <p>These shares are measured on training records.</p>
      {result.pca.components.map(item => <div className="feature-variance" key={item.name}>
        <label>{item.name} · {(100*item.share).toFixed(1)}% · {(100*item.cumulative).toFixed(1)}% total
          <progress max="1" value={Math.min(1,item.cumulative)}/></label>
      </div>)}
    </section>}
    <Rows title="View training rows" data={result.train_preview}/>
    <Rows title="View held-out rows" data={result.test_preview}/>
    <details><summary>Technical Details and source columns</summary><pre>{JSON.stringify({
      order: result.specification.order, lineage: result.lineage, pca: result.pca,
    }, null, 2)}</pre></details>
  </section>
}

export default function FeatureWorkspace() {
  const { datasetId, versionId } = useParams()
  const [query, setQuery] = useSearchParams()
  const sheet = query.get('sheet')
  const selected = query.get('preparation')
  return <Session key={JSON.stringify([datasetId,versionId,sheet,selected])} {...{datasetId,versionId,sheet,selected}}
    choose={value => {
      const next = new URLSearchParams(query)
      if (value) next.set('preparation',value)
      else next.delete('preparation')
      setQuery(next)
    }}/>
}

function Session({ datasetId, versionId, sheet, selected, choose }) {
  const scope = '/' + encodeURIComponent(datasetId) + '/versions/' + encodeURIComponent(versionId)
  const params = new URLSearchParams(sheet ? {sheet} : {})
  const path = (suffix = '', extra) => scope + '/features' + suffix + '?' + new URLSearchParams({...Object.fromEntries(params),...extra})
  const [plans,setPlans] = useState([])
  const [saved,setSaved] = useState([])
  const [guide,setGuide] = useState(null)
  const [state,setState] = useState(initial)
  const [result,setResult] = useState(null)
  const [deleteId,setDeleteId] = useState('')
  const [busy,setBusy] = useState('Opening saved preparation…')
  const [error,setError] = useState('')
  const heading = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      const signal = controller.signal
      const [items,runs] = await Promise.all([datasetRequest(scope + '/preprocessing?' + params,{signal}),datasetRequest(path(),{signal})])
      if (signal.aborted) return
      setPlans(items); setSaved(runs)
      if (selected) setGuide(await datasetRequest(path('/recommendations',{preparation_id:selected}),{signal}))
    }
    load().catch(error => { if (!controller.signal.aborted) setError(error.message) })
      .finally(() => { if (!controller.signal.aborted) setBusy('') })
    return () => controller.abort()
  }, [])

  useEffect(() => { if (result) heading.current?.focus() }, [result])

  function update(next) { setState(previous => edit(previous,next)); setResult(null); setError('') }
  function updateStep(index, values) { update({steps:state.steps.map((item,i) => i===index ? {...item,...values} : item)}) }
  async function run(label, operation) {
    setError(''); setBusy(label)
    try { await operation() } catch (error) { setError(error.message) }
    finally { setBusy('') }
  }

  return <section className="workspace shell data-workspace overview prep-workspace">
    <Link className="button" to={'/workspace/data/'+datasetId+'/prepare?'+new URLSearchParams({...Object.fromEntries(params),version:versionId})}>
      <ArrowLeft size={16}/> Back to preparation</Link>
    <p className="eyebrow">Feature engineering</p><h1>Build more useful inputs.</h1>
    <p className="section-lead">Make new inputs, review what repeats, or combine inputs into a smaller set. Your training and held-out records stay separate.</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    <Select label="Saved preparation" value={selected || ''} onChange={choose}
      options={[[ '', 'Choose a saved preview'], ...plans.map(item => [item.id, item.target + ' · ' + new Date(item.created_at).toLocaleString()])]} />
    {!busy && !plans.length && <p>Save a preparation preview first.</p>}
    {guide && <>
      <section className="data-panel"><h2>What stands out in training</h2>
        <p>{guide.training_count} training records · {guide.held_out_count} held-out records · Answer: {guide.target}</p>
        {!guide.recommendations.length && <p>No automatic suggestions were found. You can still configure a transformation.</p>}
        <ul className="data-list">{guide.recommendations.map((item,index) => <li key={index}><strong>{item.columns.join(' + ')}</strong><p>{item.reason}</p>
          {['date','log','interaction'].includes(item.kind) && <button className="button" type="button" disabled={Boolean(busy)||state.steps.length>=20}
            onClick={() => update({steps:[...state.steps,step(item.kind==='interaction'?'subtract':item.kind,item.columns[0],item.columns[1])]})}>Add suggestion for review</button>}
        </li>)}</ul>
        {guide.warnings.map(item => <p key={item}>{item}</p>)}
        {guide.correlations.length > 0 && <details><summary>Strong relationships between numerical inputs</summary><ul className="data-list">
          {guide.correlations.map(item => <li key={JSON.stringify([item.left,item.right])}>{item.left} and {item.right} · {fmt(item.value)} · {item.observations} training pairs</li>)}
        </ul></details>}
      </section>
      <form onSubmit={event => {event.preventDefault(); run('Learning from training records…', async () => {
        setResult(await datasetRequest(path(),post(requestBody(state, selected)))); setSaved(await datasetRequest(path()))
      })}}>
        <fieldset disabled={Boolean(busy)}>
        <section className="data-panel"><h2>Choose changes</h2>
          <details><summary>Leave out inputs from preparation</summary><div className="clean-options">
            {guide.original_inputs.map(name => <label key={name}><input type="checkbox" checked={state.excluded.includes(name)}
              onChange={event => update({excluded:event.target.checked?[...state.excluded,name]:state.excluded.filter(x=>x!==name)})}/>{name}</label>)}
          </div></details>
          {state.steps.map((item,i) => <fieldset className="data-panel clean-operation" key={i}><legend>Transformation {i+1}</legend>
            <Select label="Change" value={item.method} onChange={method => updateStep(i,step(method,item.column))} options={Object.entries(methodNames)}/>
            <Select label="Source column" value={item.column} onChange={column => updateStep(i,{column})} options={choices(guide.candidate_columns)}/>
            {interaction(item.method) && <Select label="Second column" value={item.other} onChange={other => updateStep(i,{other})}
              options={choices(guide.candidate_columns.filter(name=>name!==item.column))}/>}
            {item.method==='date' && <><Select label="Date format" value={item.date_format} onChange={date_format=>updateStep(i,{date_format})}
              options={[[ 'iso','Year first (2026-01-31)'],['dmy','Day first (31/01/2026)'],['mdy','Month first (01/31/2026)']]}/>
              <fieldset className="clean-options"><legend>Date parts to extract</legend>{Object.entries(parts).map(([id,label]) =>
                <label key={id}><input type="checkbox" checked={item.components.includes(id)}
                  onChange={e=>updateStep(i,{components:e.target.checked?[...item.components,id]:item.components.filter(x=>x!==id)})}/>{label}</label>)}</fieldset></>}
            {item.method==='bin' && <><Numeric label="Number of ranges" value={item.bins} min="2" max="20" required onChange={bins=>updateStep(i,{bins})}/>
              <Select label="Range strategy" value={item.strategy} onChange={strategy=>updateStep(i,{strategy})}
                options={[[ 'quantile','Aim for similar record counts'],['uniform','Use equally wide ranges']]}/></>}
            <button className="button" type="button" onClick={()=>update({steps:state.steps.filter((_,index)=>i!==index)})}>Remove transformation</button>
          </fieldset>)}
          <button className="button" type="button" disabled={state.steps.length>=20} onClick={()=>update({steps:[...state.steps,step()]})}>Add transformation</button>
        </section>
        <section className="data-panel"><h2>Choose which prepared inputs to keep</h2>
          <p>Leave settings blank to keep inputs as they are. Statistical scores describe training associations.</p>
          <div className="prep-controls">
          <Numeric label="Minimum variation (optional)" value={state.variance} min="0" step="any" onChange={variance=>update({variance})}/>
          <Numeric label="Remove inputs that move together at this threshold or higher (optional)" value={state.correlation} min="0.01" max="1" step="any" onChange={correlation=>update({correlation})}/>
          <Select label="Training score method" value={state.method} onChange={method=>update({method})} options={[[ 'none','Do not rank inputs'],
            ['f','Compare using a statistical score'],['mutual_info','Find shared information'],['model','Use scores from a small tree ensemble']]}/>
          {state.method!=='none' && <Numeric label="Number of inputs to keep" value={state.count} min="1" max="2000" required onChange={count=>update({count})}/>}
          </div>
        </section>
        <section className="data-panel"><h2>Combine inputs (optional)</h2>
          <p>Combining inputs with PCA reduces the number of columns but makes them harder to interpret.</p>
          <Select label="Combine inputs with PCA" value={state.pca} onChange={pca=>update({pca})}
            options={[[ 'none','Keep individual inputs'],['count','Choose a number of combined inputs'],['share','Keep a share of training variation']]}/>
          {state.pca==='count' && <Numeric label="Number of components" value={state.components} min="1" max="100" required onChange={components=>update({components})}/>}
          {state.pca==='share' && <Numeric label="Percent of training variation to keep" value={state.share} min="1" max="99" required onChange={share=>update({share})}/>}
          <label className="prep-check"><input type="checkbox" checked={state.allowRisky} onChange={e=>update({allowRisky:e.target.checked})}/>I checked availability at prediction time and want to keep flagged inputs.</label>
          <label className="prep-check"><input type="checkbox" checked={state.approved} onChange={e=>setState({...state,approved:e.target.checked})}/>I approve this plan for the preview.</label>
        </section>
        <button className="button primary" disabled={!state.approved} type="submit">Create feature preview <ArrowRight size={16}/></button>
        </fieldset>
      </form>
    </>}
    {result && <Results result={result} heading={heading}/>}
    <section className="data-panel"><h2>Saved feature previews</h2>
      {!saved.length && <p>No saved feature previews for this worksheet version.</p>}
      <ul className="data-list">{saved.map(item => <li key={item.id}>
        <div className="clean-inline"><button className="button" disabled={Boolean(busy)} onClick={()=>run('Opening preview…',async()=>setResult(await datasetRequest(path('/'+item.id))))}>
          {item.final_count} {item.final_count === 1 ? 'input' : 'inputs'} · {new Date(item.created_at).toLocaleString()}</button>
          <button className="button" disabled={Boolean(busy)} onClick={()=>setDeleteId(item.id)}>Remove preview</button></div>
        {deleteId===item.id && <div className="clean-inline"><span>Remove this saved preview and its fitted artifact?</span>
          <button className="button" onClick={()=>setDeleteId('')}>Keep preview</button>
          <button className="button" disabled={Boolean(busy)} onClick={()=>run('Removing preview…',async()=>{
            await datasetRequest(path('/'+item.id),{method:'DELETE'}); setDeleteId(''); if(result?.id===item.id)setResult(null)
            setSaved(await datasetRequest(path()))
          })}>Confirm removal</button></div>}
      </li>)}</ul>
    </section>
  </section>
}


