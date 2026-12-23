import useJobRunner from '../hooks/useJobRunner'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { datasetRequest } from '../services/datasets'
import { comparisonRequest, formatScore, models } from './autoMLPlan'
import { explanationLink } from './explanationPlan'

function Comparison({ run }) {
  const metric = run.metric === 'balanced_accuracy' ? 'Balanced accuracy' : 'Average absolute error (MAE)'
  const leader = run.candidates.find(item => item.id === run.leader)
  const ranked = [...run.candidates].sort((a, b) => (a.rank ?? Infinity) - (b.rank ?? Infinity))
  const format = value => formatScore(run.metric, value)
  const max = run.metric === 'balanced_accuracy' ? 1 : Math.max(1, ...run.candidates.flatMap(item => item.fold_scores))
  return <section className="data-panel" aria-labelledby="comparison-results">
    <h2 id="comparison-results">Model comparison</h2>
    {run.evaluation_ready && <Link className="button" to={explanationLink(run.dataset_id,run.version_id,run.sheet,run.id)}>Understand this model</Link>}
    {run.evaluation_ready && <Link className="button" to={'/workspace/data/'+run.dataset_id+'/versions/'+run.version_id+'/evaluations?'+
      new URLSearchParams({auto:run.id,...(run.sheet ? {sheet:run.sheet} : {})})}>Evaluate model</Link>}
    {run.candidates.some(item => item.id !== 'dummy' && item.status === 'complete') &&
      <Link className="button" to={'/workspace/data/'+run.dataset_id+'/versions/'+run.version_id+'/automl/'+run.id+'/optimization'+
        (run.sheet ? '?' + new URLSearchParams({sheet:run.sheet}) : '')}>Optimize model</Link>}
    <p>{metric} · {run.direction === 'higher' ? 'Higher is better' : 'Lower is better'} · {run.folds.length} shared groups of validation records</p>
    <p>{leader ? <><strong>Leading validation candidate</strong> · {leader.name} · {format(leader.mean)}</> : 'No model completed every validation fold.'}</p>
    {leader?.id === 'dummy' && <p className="notice">The simple reference led this comparison. The other models did not score better on these validation records.</p>}
    {run.artifact_ready && <p>The leading candidate was fitted again on all training records and saved privately.</p>}
    {run.refit_error && <p className="error" role="alert">{run.refit_error} No usable model was saved.</p>}
    <p>These scores helped choose a model during development. Independent evaluation on the held-out records belongs to Phase 9.</p>
    <ul className="data-list automl-candidates">{ranked.map(item => <li key={item.id}>
      <strong>{item.rank ? '#' + item.rank + ' · ' : ''}{item.name}</strong>
      <p>{item.status === 'complete' ? <>Average {format(item.mean)} · Standard deviation {format(item.stddev)}</> : 'Incomplete · Unranked'} · {item.duration_seconds.toFixed(2)} s</p>
      {item.error && <p className="error">{item.error}</p>}
      {item.fold_scores.length > 0 && <ol className="automl-folds" aria-label={item.name + ' fold scores'}>
        {item.fold_scores.map((value, index) => <li key={index}>
          <span>Fold {index + 1}</span><progress aria-label={'Fold ' + (index + 1)} max={max} value={value}/><strong>{format(value)}</strong>
        </li>)}
      </ol>}
    </li>)}</ul>
    <details><summary>Technical details</summary>
      <p>{run.strategy} · Seed {run.seed} · {run.training_records.length} training records</p>
      <p>{run.rationale}</p>
      <p>Worksheet version {run.version_id}{run.sheet && ' · ' + run.sheet}. Preparation {run.preparation_id}.</p>
      {run.lineage.length > 0 && <ul className="data-list">{run.lineage.map(input => <li key={input.name}>{input.name} · {input.original_columns.join(', ')}</li>)}</ul>}
    </details>
  </section>
}

export default function AutoMLWorkspace() {
  const {run:runJob}=useJobRunner()
  const { datasetId, versionId } = useParams()
  const [params] = useSearchParams()
  const preparation = params.get('preparation')
  const feature = params.get('feature')
  const runId = params.get('run')
  const sheet = params.get('sheet')
  const query = sheet ? '?' + new URLSearchParams({sheet}) : ''
  const scope = '/' + datasetId + '/versions/' + versionId
  const endpoint = scope + '/automl'
  const [source, setSource] = useState(null)
  const [runs, setRuns] = useState([])
  const [result, setResult] = useState(null)
  const [chosen, setChosen] = useState(models.map(([id]) => id))
  const [folds, setFolds] = useState('3')
  const [busy, setBusy] = useState('Loading your saved work…')
  const [error, setError] = useState('')
  const [remove, setRemove] = useState(null)
  const request = comparisonRequest(preparation, feature, chosen, folds)
  const back = '/workspace/data/' + datasetId + '/prepare?' + new URLSearchParams({version:versionId, ...(sheet && {sheet})})

  useEffect(() => {
    const controller = new AbortController()
    const options = {signal: controller.signal}
    setBusy('Loading your saved work…')
    setSource(null); setResult(null); setError('')
    Promise.all([
      datasetRequest(endpoint + query, options),
      preparation ? datasetRequest(scope + '/preprocessing/' + preparation + query, options) : null,
      runId ? datasetRequest(endpoint + '/' + runId + query, options) : null,
    ]).then(([saved, report, opened]) => {
      if (!controller.signal.aborted) { setRuns(saved); setSource(report); setResult(opened) }
    }).catch(reason => { if (!controller.signal.aborted) setError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setBusy('') })
    return () => controller.abort()
  }, [endpoint, query, scope, preparation, feature, runId])

  async function action(message, operation) {
    setBusy(message); setError('')
    try { await operation() } catch (reason) { setError(reason.message) }
    finally { setBusy('') }
  }

  function submit(event) {
    event.preventDefault()
    action('Training and comparing models…', async () => {
      setResult(null)
      const run = await runJob(datasetId,versionId,sheet,{kind:'automl',settings:request})
      setResult(run)
      setRuns(previous => [run, ...previous])
    })
  }

  return <section className="workspace shell data-workspace overview prep-workspace automl">
    <Link className="button" to={back}>Back to preparation</Link>
    <p className="eyebrow">Build a model</p>
    <h1>Compare your first models.</h1>
    <p className="section-lead">Try a few approaches on your training records. Your held-out records stay sealed for a fair check later.</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {source ? <form className="data-panel" onSubmit={submit}>
      <h2>Choose what to compare</h2>
      <p>{source.filename} · Predict {source.spec.task === 'classification' ? 'a category' : 'a number'} · {source.spec.target}</p>
      <p>{source.split.train_rows} training records · {feature ? 'Saved engineered inputs' : 'Saved prepared inputs'}</p>
      <fieldset disabled={Boolean(busy)} className="automl-options">
        <legend>Candidate models</legend>
        {models.map(([id, label]) => <label className="prep-check" key={id}><input type="checkbox"
          checked={chosen.includes(id)} onChange={event => setChosen(previous => event.target.checked
            ? [...previous, id] : previous.filter(value => value !== id))}/>{label}</label>)}
        <label className="data-field">Validation folds
          <select value={folds} onChange={event => setFolds(event.target.value)}>
            {[2,3,4,5].map(count => <option key={count} value={count}>{count}</option>)}
          </select>
        </label>
      </fieldset>
      <p>Each fold holds back a different part of the training records. Every candidate uses the same folds.</p>
      <button className="button primary" disabled={Boolean(busy) || !request}>Train and compare models</button>
    </form> : !busy && <p>Save a preparation preview to start a new comparison.</p>}
    {result && <Comparison run={result}/>}
    <section className="data-panel">
      <h2>Saved comparisons</h2>
      {!busy && !runs.length && <p>No comparisons saved for this worksheet version yet.</p>}
      <ul className="data-list">{runs.map(run => <li key={run.id}>
        <div className="clean-inline">
          <button className="button" disabled={Boolean(busy)} onClick={() => action('Opening comparison…', async () =>
            setResult(await datasetRequest(endpoint + '/' + run.id + query)))}>
            {run.target} · {new Date(run.created_at).toLocaleString()}
          </button>
          <button className="button" disabled={Boolean(busy)} onClick={() => setRemove(run.id)}>Remove comparison</button>
        </div>
        {remove === run.id && <div className="clean-inline">
          <p>Remove this comparison and its saved model?</p>
          <button className="button" onClick={() => setRemove(null)}>Keep comparison</button>
          <button className="button" disabled={Boolean(busy)} onClick={() => action('Removing comparison…', async () => {
            await datasetRequest(endpoint + '/' + run.id + query, {method:'DELETE'})
            setRuns(previous => previous.filter(item => item.id !== run.id))
            setResult(previous => previous?.id === run.id ? null : previous)
            setRemove(null)
          })}>Confirm removal</button>
        </div>}
      </li>)}</ul>
    </section>
  </section>
}
