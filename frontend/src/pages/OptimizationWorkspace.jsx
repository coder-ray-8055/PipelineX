import useJobRunner from '../hooks/useJobRunner'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { datasetRequest } from '../services/datasets'
import { formatScore } from './autoMLPlan'
import { searchBudget, starterSpace } from './optimizationPlan'
import { explanationLink } from './explanationPlan'

const labels = {
  C: 'Regularization setting', alpha: 'Regularization strength', n_estimators: 'Number of trees',
  max_depth: 'Maximum tree depth', min_samples_split: 'Minimum records to split',
  min_samples_leaf: 'Minimum records at a leaf', max_features: 'Inputs available per split',
  class_weight: 'Category weighting',
}
const valueLabel = value => value === null ? 'Default' : String(value)

function Results({ run }) {
  const format = score => formatScore(run.metric, score)
  const scale = run.metric === 'balanced_accuracy' ? 1 : Math.max(1, run.baseline_score,
    ...run.trials.flatMap(trial => trial.fold_scores))
  const trials = [...run.trials].sort((a,b) => (a.rank ?? Infinity) - (b.rank ?? Infinity) || a.number - b.number)
  const outcomes = {improved:'Improved on the development folds', matched:'Matched the baseline within score tolerance',
    degraded:'The baseline remains preferable on these development scores'}
  return <section className="data-panel" aria-labelledby="optimization-results">
    <h2 id="optimization-results">Optimization results</h2>
    {run.evaluation_ready && <Link className="button" to={explanationLink(run.dataset_id,run.version_id,run.sheet,run.source_run_id,run.id)}>Understand this model</Link>}
    {run.evaluation_ready && <Link className="button" to={'/workspace/data/'+run.dataset_id+'/versions/'+run.version_id+'/evaluations?'+
      new URLSearchParams({auto:run.source_run_id,opt:run.id,...(run.sheet ? {sheet:run.sheet} : {})})}>Evaluate model</Link>}
    <p>{run.candidate_name} · {run.metric === 'balanced_accuracy' ? 'Balanced accuracy' : 'Average absolute error (MAE)'}
      {' · '}{run.direction === 'higher' ? 'Higher is better' : 'Lower is better'}</p>
    <p><strong>Baseline</strong> {format(run.baseline_score)} · <strong>Best trial</strong> {format(run.optimized_score)}</p>
    {run.outcome && <p><strong>{outcomes[run.outcome]}</strong> · Difference {run.improvement > 0 ? '+' : ''}
      {run.metric === 'balanced_accuracy' ? (100 * run.improvement).toFixed(2) + ' percentage points' : format(run.improvement)}</p>}
    <p>{run.executed_trials} of {run.requested_trials} trials started · {trials.filter(t => t.status === 'complete').length} finished · {trials.filter(t => t.status === 'failed').length} failed</p>
    {run.status === 'timeout' && <p className="notice">The search reached its time limit. Completed scores remain available.</p>}
    {run.refit_error && <p className="error" role="alert">{run.refit_error}</p>}
    {run.artifact_ready && <p>The optimized pipeline was refitted and saved separately from your original model.</p>}
    <p>These development scores helped select settings and can overstate performance. Independent evaluation on held-out records belongs to Phase 9.</p>
    {run.best_parameters && <details><summary>Best model settings</summary>
      <pre>{JSON.stringify(run.best_parameters,null,2)}</pre></details>}
    {trials.length > 0 && <div className="data-table" role="region" aria-label="Trial comparison" tabIndex={0}>
      <table><thead><tr>{['Trial','Rank','Status','Average','Spread','Fit time'].map(name => <th key={name} scope="col">{name}</th>)}</tr></thead>
        <tbody>{trials.map(trial => <tr key={trial.number}>
          <th scope="row">{trial.number}</th><td>{trial.rank ?? '—'}</td><td>{trial.status}</td><td>{format(trial.mean)}</td>
          <td>{format(trial.stddev)}</td><td>{trial.duration_seconds?.toFixed(2) ?? '—'} s</td>
        </tr>)}</tbody></table>
    </div>}
    {trials.map(trial => <details key={trial.number}><summary>Trial {trial.number} · {trial.status}</summary>
      <p>{Object.entries(trial.parameters).map(([name,value]) => (labels[name] ?? name)+' '+valueLabel(value)).join(' · ')}</p>
      {trial.error && <p className="error">{trial.error}</p>}
      <ol className="automl-folds">{trial.fold_scores.map((score,index) => <li key={index}>
        <span>Fold {index+1}</span><progress aria-label={'Trial '+trial.number+' fold '+(index+1)} value={score} max={scale}/>
        <strong>{format(score)}</strong></li>)}</ol>
    </details>)}
    <details><summary>Source and verification details</summary>
      <p>{run.exact_identity_verified ? 'Exact training-data fingerprint matched.' : 'This older comparison has no original training fingerprint.'}
        {' '}{run.baseline_replayed ? 'Original fold scores reproduced.' : 'Original fold-score replay did not finish.'}</p>
      <p>{run.rationale}</p>
    </details>
  </section>
}

export default function OptimizationWorkspace() {
  const {run:runJob}=useJobRunner()
  const {datasetId,versionId,sourceId} = useParams()
  const [params] = useSearchParams()
  const sheet = params.get('sheet')
  const query = sheet ? '?' + new URLSearchParams({sheet}) : ''
  const scope = '/'+datasetId+'/versions/'+versionId
  const endpoint = scope+'/automl/'+sourceId+'/optimization'
  const [options,setOptions] = useState(null)
  const [candidate,setCandidate] = useState('')
  const [space,setSpace] = useState({})
  const [strategy,setStrategy] = useState('grid')
  const [trials,setTrials] = useState('2')
  const [saved,setSaved] = useState([])
  const [result,setResult] = useState(null)
  const [busy,setBusy] = useState('Loading model settings…')
  const [error,setError] = useState('')
  const [remove,setRemove] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    const read = suffix => datasetRequest(endpoint+suffix+query,{signal:controller.signal})
    Promise.all([read('/options'),read('')]).then(([data,history]) => {
      if (controller.signal.aborted) return
      setOptions(data); setSaved(history)
      const first = data.candidates[0]
      setCandidate(first?.id ?? ''); setSpace(first ? starterSpace(first.space) : {})
      if (params.get('result')) return read('/'+params.get('result')).then(report=>{if(!controller.signal.aborted)setResult(report)})
    }).catch(reason => { if (!controller.signal.aborted) setError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setBusy('') })
    return () => controller.abort()
  }, [endpoint,query,params.get('result')])

  const chosen = options?.candidates.find(item => item.id === candidate)
  const budget = chosen && searchBudget(space,strategy,trials,options.folds,options.max_trials)

  async function action(message, operation) {
    setBusy(message); setError('')
    try { await operation() } catch (reason) { setError(reason.message) }
    finally { setBusy('') }
  }

  function submit(event) {
    event.preventDefault()
    if (!budget?.valid) return
    action('Checking original scores and trying model settings…', async () => {
      setResult(null)
      const run = await runJob(datasetId,versionId,sheet,{kind:'optimization',source_id:sourceId,settings:{candidate,strategy,space,trials:strategy === 'random' ? budget.trials : null}})
      setResult(run); setSaved(items => [run,...items])
    })
  }

  return <section className="workspace shell data-workspace overview prep-workspace automl">
    <Link className="button" to={'/workspace/data'+scope+'/automl?'+new URLSearchParams({run:sourceId,...(sheet && {sheet})})}>Back to model comparison</Link>
    <p className="eyebrow">Optimize a model</p><h1>Find better model settings.</h1>
    <p className="section-lead">Try different settings on the same validation records. Save the new result separately from your original model.</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {chosen ? <form className="data-panel" onSubmit={submit}>
      <h2>Choose a search</h2>
      <fieldset disabled={Boolean(busy)}>
        <label className="data-field">Candidate model<select value={candidate} onChange={event => {
          const next = options.candidates.find(item => item.id === event.target.value)
          setCandidate(next.id); setSpace(starterSpace(next.space))
        }}>{options.candidates.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label className="data-field">Search strategy<select value={strategy} onChange={event => setStrategy(event.target.value)}>
          <option value="grid">Grid search · Try every chosen combination</option>
          <option value="random">Randomized search · Try a repeatable sample</option>
        </select></label>
        <div className="prep-controls">{Object.entries(chosen.space).map(([name,values]) =>
          <fieldset key={name}><legend>{labels[name] ?? name}</legend>{values.map(value =>
            <label className="prep-check" key={String(value)}><input type="checkbox" checked={space[name]?.includes(value) ?? false}
              onChange={event => setSpace(previous => ({...previous,[name]:event.target.checked
                ? [...previous[name],value] : previous[name].filter(item => item !== value)}))}/>{valueLabel(value)}</label>)}</fieldset>)}</div>
        {strategy === 'random' && <label className="data-field">Trials to run<input type="number" min="1" max={options.max_trials}
          value={trials} onChange={event => setTrials(event.target.value)}/></label>}
      </fieldset>
      <p>{budget.combinations} combinations · {options.folds} saved folds · Up to {options.max_trials} trials and {options.max_fits} fits</p>
      <p aria-live="polite">{budget.valid ? 'Estimated model fits: '+budget.fits+' including baseline replay and final refit.' :
        'Choose at least one value per setting and keep the search within its trial limit.'}</p>
      <button className="button primary" disabled={Boolean(busy) || !budget.valid}>Run optimization</button>
    </form> : options && <p>No eligible candidate completed every fold in this comparison.</p>}
    {result && <Results run={result}/>}
    <section className="data-panel"><h2>Saved optimization runs</h2>
      {!busy && !saved.length && <p>No optimization runs for this comparison yet.</p>}
      <ul className="data-list">{saved.map(item => <li key={item.id}><div className="clean-inline">
        <button className="button" disabled={Boolean(busy)} onClick={() => action('Opening optimization…',async () =>
          setResult(await datasetRequest(endpoint+'/'+item.id+query)))}>{item.candidate_name} · {new Date(item.created_at).toLocaleString()}</button>
        <button className="button" disabled={Boolean(busy)} onClick={() => setRemove(item.id)}>Remove optimization</button></div>
        {remove === item.id && <div className="clean-inline"><p>Remove this search and its optimized model?</p>
          <button className="button" onClick={() => setRemove(null)}>Keep run</button>
          <button className="button" disabled={Boolean(busy)} onClick={() => action('Removing optimization…',async () => {
            await datasetRequest(endpoint+'/'+item.id+query,{method:'DELETE'})
            setSaved(items => items.filter(run => run.id !== item.id))
            setResult(previous => previous?.id === item.id ? null : previous)
            setRemove(null)
          })}>Confirm removal</button></div>}
      </li>)}</ul>
    </section>
  </section>
}
