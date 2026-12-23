import useJobRunner from '../hooks/useJobRunner'
import {useEffect,useState} from 'react'
import {Link,useParams,useSearchParams} from 'react-router-dom'
import {datasetRequest,datasetUrl} from '../services/datasets'
import {requestId} from '../services/pipelines'

const post=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})

export default function PredictionWorkspace({exportOnly=false}) {
  const {run:runJob}=useJobRunner()
  const {datasetId,versionId}=useParams()
  const [params]=useSearchParams()
  const sheet=params.get('sheet')
  const scope='/'+datasetId+'/versions/'+versionId
  const root=scope+(exportOnly ? '/exports' : '/predictions')
  const query=new URLSearchParams(sheet===null ? {} : {sheet})
  const url=(suffix='',extra={})=>root+suffix+'?'+new URLSearchParams({...Object.fromEntries(query),...extra})
  const [models,setModels]=useState([])
  const [selected,setSelected]=useState((params.get('auto') ?? params.get('auto_id') ?? '')+'/'+(params.get('opt') ?? params.get('optimization_id') ?? ''))
  const [schema,setSchema]=useState(null)
  const [values,setValues]=useState({})
  const [custom,setCustom]=useState({})
  const [mode,setMode]=useState('single')
  const [file,setFile]=useState(null)
  const [types,setTypes]=useState({})
  const [preview,setPreview]=useState(null)
  const [savedPreviews,setSavedPreviews]=useState([])
  const [approved,setApproved]=useState(false)
  const [result,setResult]=useState(null)
  const [rows,setRows]=useState([])
  const [history,setHistory]=useState([])
  const [busy,setBusy]=useState('')
  const [error,setError]=useState('')
  const [offset,setOffset]=useState(0)
  const [deleteId,setDeleteId]=useState(null)
  const [requestKey,setRequestKey]=useState(null)
  const model=models.find(item=>item.auto_id+'/'+(item.optimization_id ?? '')===selected)
  const selection=model ? {auto_id:model.auto_id,optimization_id:model.optimization_id} : null
  const selectionQuery=model ? {auto_id:model.auto_id,...(model.optimization_id ? {optimization_id:model.optimization_id} : {})} : {}

  useEffect(()=>{
    let active=true
    Promise.all([datasetRequest(url('/options')),datasetRequest(url())]).then(([options,saved])=>{
      if(active){setModels(options);setHistory(saved);const item=saved.find(value=>value.id===params.get('result'))
        if(item)openReport(item).catch(reason=>{if(active)setError(reason.message)})}
    }).catch(reason=>{if(active)setError(reason.message)})
    return ()=>{active=false}
  },[root,sheet])
  useEffect(()=>{
    let active=true
    setSchema(null);setValues({});setCustom({});setPreview(null);setTypes({});setApproved(false);setRequestKey(null);setFile(null)
    if(model && !exportOnly) datasetRequest(url('/schema',selectionQuery)).then(value=>{if(active)setSchema(value)})
      .catch(reason=>{if(active)setError(reason.message)})
    return ()=>{active=false}
  },[selected,models,exportOnly])

  async function action(message,operation) {
    setBusy(message);setError('')
    try {await operation()} catch(reason){setError(reason.message)}
    finally {setBusy('')}
  }

  async function refresh(){setHistory(await datasetRequest(url()))}
  async function refreshPreviews(){if(!exportOnly)setSavedPreviews(await datasetRequest(url('/batch/previews')))}
  async function openReport(item,start=0){
    setResult(item)
    if(!exportOnly){
      const page=await datasetRequest(url('/'+item.id+'/preview',{offset:String(start),limit:'25'}))
      setRows(page.rows);setOffset(start)
    }
  }
  function edit(){setApproved(false);setRequestKey(null)}
  function editBatch(){edit();setPreview(null)}
  function key(){const id=requestKey ?? requestId();setRequestKey(id);return id}

  async function makePrediction(){
    const inputs=Object.fromEntries(schema.fields.map(field=>[field.name,values[field.name]!==null && values[field.name]!==undefined && types[field.name] && field.kind!=='category'
      ? {type:types[field.name],value:values[field.name]} : values[field.name] ?? null]))
    const data=await datasetRequest(url('/single'),post({...selection,schema_identity:schema.identity,request_id:key(),inputs}))
    await openReport(data);await refresh()
  }
  async function validateBatch(){
    const form=new FormData()
    form.append('file',file);form.append('auto_id',selection.auto_id)
    if(selection.optimization_id) form.append('optimization_id',selection.optimization_id)
    form.append('types',JSON.stringify(types))
    setPreview(await datasetRequest(url('/batch/preview'),{method:'POST',body:form}))
    await refreshPreviews()
    setApproved(false);setRequestKey(null)
  }
  async function batch(){
    const data=await runJob(datasetId,versionId,sheet,{kind:'prediction',settings:{...selection,schema_identity:schema.identity,request_id:key(),preview_id:preview.id,preview_identity:preview.preview_identity,approved}})
    await openReport(data);await refresh()
  }
  async function downloadModel(){
    const data=await runJob(datasetId,versionId,sheet,{kind:'export',settings:{...selection,request_id:key(),approved}})
    await openReport(data);await refresh()
  }
  return <section className="workspace shell data-workspace overview">
    <p className="eyebrow">{exportOnly ? 'Export workspace' : 'Prediction workspace'}</p>
    <h1>{exportOnly ? 'Download your work.' : 'Make a prediction.'}</h1>
    <p className="section-lead">{exportOnly ? 'Download the fitted model and its saved transformations for trusted local use.' :
      'Use your chosen fitted model to predict an answer for new information.'}</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    <fieldset disabled={Boolean(busy)} className="pipeline-fieldset">
      <section className="data-panel"><h2>Choose a fitted model</h2>
        <label className="data-field">Model<select value={selected} onChange={e=>{setSelected(e.target.value);setResult(null);edit()}}>
          <option value="/">Choose a model</option>{models.map(item=><option key={item.auto_id+'/'+(item.optimization_id ?? '')}
            value={item.auto_id+'/'+(item.optimization_id ?? '')}>{item.name} · {item.optimization_id ? 'Optimized' : 'Baseline'} · {item.target}</option>)}
        </select></label>
        {!models.length && <p>No compatible fitted models are saved for this worksheet.</p>}
      </section>
      {model && exportOnly && <section className="data-panel">
        <h2>Complete fitted pipeline</h2><p>The ZIP includes the model, source requirements, input schema, feature lineage and dependency versions.
        Joblib files can execute code when loaded. Use only trusted exports in a compatible PipelineX Python environment.</p>
        <label className="prep-check"><input type="checkbox" checked={approved} onChange={e=>{setApproved(e.target.checked);setRequestKey(null)}}/>Export this exact fitted model</label>
        <button className="button primary" disabled={!approved} onClick={()=>action('Verifying export reload…',downloadModel)}>Generate model export</button>
      </section>}
      {schema && !exportOnly && <section className="data-panel">
        <h2>What information will you provide?</h2>
        <div className="clean-inline"><button className="button" aria-pressed={mode==='single'} onClick={()=>{setMode('single');edit()}}>One record</button>
          <button className="button" aria-pressed={mode==='batch'} onClick={()=>{setMode('batch');edit()}}>Multiple records</button></div>
        {mode==='single' ? <>
          {schema.fields.map(field=><div className="data-field" key={field.name}>
            <label>{field.name}{field.allows_missing ? ' (optional)' : ''}
              {field.kind==='category' && field.categories.length ? <select value={custom[field.name] ? 'new' : values[field.name]?.category_key ?? ''}
                onChange={e=>{const isNew=e.target.value==='new';setCustom(old=>({...old,[field.name]:isNew}));setValues(old=>({...old,[field.name]:isNew ? {type:field.types[0],value:''} : e.target.value ? {category_key:e.target.value} : null}));edit()}}>
                <option value="">Choose a category</option>{field.categories.filter(item=>item.key!=='<PipelineX missing>').map(item=><option key={item.key} value={item.key}>{item.label}</option>)}
                {field.types.length>0 && <option value="new">Enter a new category</option>}
              </select> : <input type="text" value={values[field.name] ?? ''} placeholder={field.kind==='date' ? field.dates.join(' / ') : ''}
                onChange={e=>{setValues(old=>({...old,[field.name]:e.target.value || null}));edit()}}/>}
            </label>
            {field.kind!=='category' && field.categories.length>0 && field.types.length!==1 && <label>Original value type<select value={types[field.name] ?? ''}
              onChange={event=>{setTypes(old=>({...old,[field.name]:event.target.value}));edit()}}>
              <option value="">Choose a type</option>{field.types.map(type=><option key={type} value={type}>{type}</option>)}</select></label>}
            {custom[field.name] && <><label>Original category type<select value={values[field.name]?.type} onChange={e=>{
              setValues(old=>({...old,[field.name]:{...old[field.name],type:e.target.value}}));edit()
            }}>{field.types.map(type=><option key={type} value={type}>{type}</option>)}</select></label>
              <label>New category<input value={values[field.name]?.value ?? ''} onChange={e=>{
                setValues(old=>({...old,[field.name]:{...old[field.name],value:e.target.value}}));edit()
              }}/></label></>}
          </div>)}
          <button className="button primary" onClick={()=>action('Making your prediction…',makePrediction)}>Make prediction</button>
        </> : <>
          <p>Use the model-specific template. CSV columns must match the saved model inputs. Review errors before running.</p>
          <a className="button" href={datasetUrl(url('/template',selectionQuery))}>Download CSV template</a>
          <label className="data-field">Choose prediction CSV<input type="file" accept=".csv,text/csv"
            onChange={e=>{setFile(e.target.files[0] ?? null);editBatch()}}/></label>
          {schema.fields.filter(field=>field.types.length!==1 && (field.kind==='category' || field.categories.length>0)).map(field=><label className="data-field" key={field.name}>
            Original value type for {field.name}<select value={types[field.name] ?? ''} onChange={e=>{setTypes(old=>({...old,[field.name]:e.target.value}));editBatch()}}>
              <option value="">Choose the original type</option>{field.types.map(type=><option key={type} value={type}>{type}</option>)}
            </select></label>)}
          <button className="button" disabled={!file} onClick={()=>action('Validating CSV…',validateBatch)}>Preview batch</button>
          <button className="button" onClick={()=>action('Opening saved previews…',refreshPreviews)}>Manage saved batch previews</button>
          {savedPreviews.map(item=><div key={item.id} className="clean-inline"><p>{item.count} records · {new Date(item.created_at).toLocaleString()}</p>
            {deleteId===item.id ? <button className="button" onClick={()=>action('Removing preview…',async()=>{
              await datasetRequest(url('/batch/previews/'+item.id),{method:'DELETE'});if(preview?.id===item.id)editBatch();setDeleteId(null);await refreshPreviews()
            })}>Confirm preview removal</button> : <button className="button" onClick={()=>setDeleteId(item.id)}>Remove preview</button>}</div>)}
          {preview && <><p>{preview.count} records are ready for prediction.</p>
            <ul className="data-list">{preview.warnings.map(warning=><li key={warning}>{warning}</li>)}</ul>
            <div className="data-table" role="region" aria-label="Batch input preview" tabIndex={0}><table><thead><tr>{schema.fields.map(field=><th scope="col" key={field.name}>{field.name}</th>)}</tr></thead>
              <tbody>{preview.rows.map((row,index)=><tr key={index}>{schema.fields.map(field=><td key={field.name}>{row[field.name] || 'Missing'}</td>)}</tr>)}</tbody></table></div>
            <label className="prep-check"><input type="checkbox" checked={approved} onChange={e=>setApproved(e.target.checked)}/>Approve these exact inputs</label>
            <button className="button primary" disabled={!approved} onClick={()=>action('Predicting the batch…',batch)}>Run batch prediction</button>
            <button className="button" onClick={()=>action('Removing preview…',async()=>{
              await datasetRequest(url('/batch/previews/'+preview.id),{method:'DELETE'});editBatch()
            })}>Discard saved preview</button></>}
        </>}
      </section>}
      {result && <section className="data-panel"><h2>{exportOnly ? 'Your export is ready' : 'Prediction results'}</h2>
        {exportOnly ? <p>Reload verified · {result.bytes.toLocaleString()} bytes</p> : <>
          <p>{result.count} new {result.count===1 ? 'record' : 'records'} · {result.target}</p>
          <ul className="data-list">{result.warnings?.map(warning=><li key={warning}>{warning}</li>)}</ul>
          <div className="data-table" role="region" aria-label="Prediction results table" tabIndex={0}><table><thead><tr><th scope="col">Record</th><th scope="col">Prediction</th>{result.classes?.map(item=><th scope="col" key={item.key}>{item.label} probability</th>)}</tr></thead>
            <tbody>{rows.map(row=><tr key={row.record}><th scope="row">{row.record}</th><td>{typeof row.prediction==='number' ? row.prediction.toLocaleString(undefined,{maximumSignificantDigits:12}) : row.prediction}</td>
              {result.classes?.map((item,index)=><td key={item.key}>{row.probabilities ? (row.probabilities[index]*100).toFixed(2)+'%' : 'Unavailable'}</td>)}</tr>)}</tbody></table></div>
          <button className="button" disabled={!offset} onClick={()=>action('Opening records…',()=>openReport(result,offset-25))}>Previous</button>
          <button className="button" disabled={offset+25>=result.count} onClick={()=>action('Opening records…',()=>openReport(result,offset+25))}>Next</button>
        </>}
        <a className="button primary" href={datasetUrl(url('/'+result.id+'/download'))}>{exportOnly ? 'Download ZIP' : 'Download results CSV'}</a>
        <details><summary>Technical details</summary><p>Model checksum: {result.selection.artifact}</p><p>Schema: {result.schema_identity}</p></details>
      </section>}
      <section className="data-panel"><h2>{exportOnly ? 'Saved exports' : 'Prediction history'}</h2>
        {!history.length && <p>No saved results yet.</p>}
        <ul className="data-list">{history.map(item=><li key={item.id}>
          <button className="button" onClick={()=>action('Opening result…',()=>openReport(item))}>{new Date(item.created_at).toLocaleString()} · {exportOnly ? 'Model export' : item.count+' records'}</button>
          {deleteId===item.id ? <><button className="button" onClick={()=>action('Removing result…',async()=>{
            await datasetRequest(url('/'+item.id),{method:'DELETE'});if(result?.id===item.id)setResult(null);setDeleteId(null);await refresh()
          })}>Confirm removal</button><button className="button" onClick={()=>setDeleteId(null)}>Keep result</button></> :
          <button className="button" onClick={()=>setDeleteId(item.id)}>Remove</button>}
        </li>)}</ul>
      </section>
    </fieldset>
    <Link className="button" to={'/workspace/data/'+datasetId+'/versions/'+versionId+(exportOnly ? '/predictions?' : '/exports?')+
      new URLSearchParams({...Object.fromEntries(query),auto:model?.auto_id ?? '',opt:model?.optimization_id ?? ''})}>{exportOnly ? 'Make predictions' : 'Export a fitted model'}</Link>
  </section>
}
