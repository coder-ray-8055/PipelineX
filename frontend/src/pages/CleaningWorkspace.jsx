import { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Download } from 'lucide-react'

import { datasetRequest, datasetUrl } from '../services/datasets'
import { Facts, DataPreview, Findings } from '../components/DatasetOverview'
import { OperationEditor } from '../components/CleaningControls'
import { Approvals, Comparison } from '../components/CleaningResult'
import { canApply, editPlan, errorState, learned, methods, operation, operationPayload, restoreBody, withPreview } from './cleaningPlan'
import { readPreferences } from './workspaceChoices'

const initial = () => editPlan({}, [])
const post = body => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export function CleaningWorkspace() {
  const { datasetId } = useParams()
  const [search] = useSearchParams()
  return <CleaningSession key={JSON.stringify([datasetId, search.toString()])} datasetId={datasetId} search={search}/>
}

function CleaningSession({ datasetId, search }) {
  const preferences = (() => {
    try { return readPreferences(window.localStorage) } catch { return {} }
  })()
  const requested = search.get('goal') || preferences.goal
  const goal = ['number', 'category'].includes(requested) ? requested : 'understand'
  const sheet = search.get('sheet')
  const query = new URLSearchParams({ goal, ...(sheet === null ? {} : { sheet }) }).toString()
  const root = '/' + encodeURIComponent(datasetId)
  const [review, setReview] = useState(null)
  const [state, setState] = useState(initial)
  const [versions, setVersions] = useState(null)
  const [history, setHistory] = useState([])
  const [view, setView] = useState(null)
  const [result, setResult] = useState(null)
  const [restore, setRestore] = useState(null)
  const [target, setTarget] = useState('')
  const [busy, setBusy] = useState('Opening your data…')
  const [single, setSingle] = useState(null)
  const [notice, setNotice] = useState('')
  const resultHeading = useRef(null)
  const previewHeading = useRef(null)
  const id = useRef(0)
  const activeGoal = goal === 'understand' ? review?.target_goal || goal : goal

  const path = (suffix, extra = '') => root + suffix + '?' + query + extra
  async function load(signal) {
    const read = endpoint => datasetRequest(path(endpoint), { signal })
    const [data, list, log] = await Promise.all([read('/cleaning/recommendations'), read('/versions'), read('/history')])
    if (signal?.aborted) return
    setReview(data); setVersions(list); setHistory(log); setTarget(data.target || '')
  }

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).catch(error => {
      if (error.name !== 'AbortError') setState(current => errorState(current, error))
    }).finally(() => { if (!controller.signal.aborted) setBusy('') })
    return () => controller.abort()
  }, [])

  useEffect(() => { if (result) resultHeading.current?.focus() }, [result])
  useEffect(() => { if (state.preview || single) previewHeading.current?.focus() }, [state.preview, single])

  async function run(status, task) {
    setBusy(status)
    setState(current => ({ ...current, error: '' }))
    try { await task() } catch (error) { setState(current => errorState(current, error)) }
    finally { setBusy('') }
  }

  function edit(operations) {
    setState(current => editPlan(current, operations))
    setSingle(null)
  }

  function add(method, names = [], recommendation = null) {
    const entry = operation(++id.current, method, names)
    entry.recommendation = recommendation
    const column = review.profile.columns.find(column => column.name === names[0])
    if (method === 'fill_constant' && column?.role === 'number') entry.value.type = 'number'
    if (method === 'fill_constant' && column?.parsed_type === 'bool') entry.value.type = 'false'
    edit([...state.operations, entry])
  }

  function namesBefore(index) {
    let names = review.profile.columns.map(item => item.name)
    for (const entry of state.operations.slice(0, index)) {
      if (entry.method === 'rename' && entry.name.trim()) names = names.map(name => name === entry.columns[0] ? entry.name.trim() : name)
      if (entry.method === 'drop_columns') names = names.filter(name => !entry.columns.includes(name))
      if (entry.method === 'reorder' && entry.columns.length === names.length) names = entry.columns
    }
    return names
  }

  function move(index, delta) {
    const operations = [...state.operations]
    ;[operations[index], operations[index + delta]] = [operations[index + delta], operations[index]]
    edit(operations)
  }

  function preview(only) {
    return run('Checking what would change…', async () => {
      setSingle(null)
      setState(current => withPreview(current, null))
      const plan = { sheet: review.sheet, source_version: review.active, goal: activeGoal,
        operations: (only ? [only] : state.operations).map(operationPayload) }
      const response = await datasetRequest(root + '/cleaning/preview', post(plan))
      if (only) setSingle(response)
      else setState(current => withPreview(current, { ...response, plan }))
    })
  }

  function apply() {
    if (!canApply(state)) return
    return run('Applying your approved plan…', async () => {
      const approved = state.preview
      const created = await datasetRequest(root + '/cleaning/apply', post({
        ...approved.plan, preview_token: approved.preview_token, approved: state.approved,
        confirm_target: state.confirm_target, confirm_removal: state.confirm_removal,
      }))
      edit([])
      setView(null)
      setResult({ ...created, comparison: { ...created.comparison, examples: approved.examples } })
      await load()
    })
  }

  function confirmTarget() {
    return run('Saving your prediction column…', async () => {
      await datasetRequest(root + '/cleaning/target', post({
        sheet: review.sheet, source_version: review.active, goal: activeGoal, column: target || null,
      }))
      edit(state.operations)
      await load()
    })
  }

  function inspect(version, offset = 0) {
    return run('Opening this version…', async () => {
      const prefix = '/versions/' + version.id
      const page = await datasetRequest(path(prefix + '/preview', '&offset=' + offset))
      const profile = view?.version.id === version.id ? view.profile : await datasetRequest(path(prefix + '/profile'))
      setView({ version, page, profile })
    })
  }

  function restoreVersion() {
    const body = restoreBody(review.sheet, versions.active, Boolean(restore))
    if (!body) return
    return run('Restoring the selected version…', async () => {
      await datasetRequest(root + '/versions/' + restore + '/restore', post(body))
      setNotice('The selected version is now active. Your other versions are still available.')
      setRestore(null); setView(null); setResult(null); edit([])
      await load()
    })
  }

  const explore = version => '/workspace/data' + root + '/explore?' + query + '&version=' + encodeURIComponent(version)
  const download = (version, format) => datasetUrl(path('/versions/' + version.id + '/download', '&format=' + format))
  const changed = result && (result.comparison.changed_cells || result.comparison.removed_rows ||
    result.comparison.removed_columns.length || result.comparison.reordered || Object.keys(result.comparison.renamed_columns || {}).length)
  const previewData = state.preview || single

  return <section className="workspace shell data-workspace overview cleaning-workspace">
    <Link className="button" to="/workspace/data" state={{ goal }}><ArrowLeft size={16}/> Back to spreadsheet</Link>
    <p className="eyebrow">Improve your data</p>
    <h1>Let's make your data better.</h1>
    {busy && <p role="status" className="notice">{busy}</p>}
    {notice && <p role="status" className="notice">{notice}</p>}
    {state.error && <p role="alert" className="error">{state.error}</p>}
    {state.error && <button className="button" disabled={Boolean(busy)} onClick={() => run('Refreshing the active version…', async () => {
      await load(); edit(state.operations); setView(null); setResult(null); setRestore(null)
    })}>Refresh active version</button>}
    {review && <>
      <p className="section-lead">{review.profile.dataset.filename}{review.sheet ? ' · ' + review.sheet : ''}</p>
      <Facts entries={[[ 'Quality estimate', review.profile.quality.overall + ' / 100'], ['Records', review.profile.rows],
        ['Columns', review.profile.column_count], ['Findings to review', review.profile.issues.length]]}/>
      {result && <section className="data-panel">
        <h2 tabIndex={-1} ref={resultHeading}>{changed ? 'Your data has been improved.' : result.comparison.deferred.length ? 'Your rules were saved for later.' : 'Your data stayed the same.'}</h2>
        <p>A new version was saved. You can inspect the remaining findings and restore an earlier version below.</p>
        <div className="clean-inline"><Link className="button primary" to={explore(result.id)}>Explore improved data</Link><button className="button" disabled={Boolean(busy)} onClick={() => inspect(result)}>View updated data</button>
          <a className="button" href={download(result, 'csv')}><Download size={16}/> Download CSV</a>
          <a className="button" href={download(result, 'xlsx')}><Download size={16}/> Download XLSX</a><a className="button" href="#version-history">View change history</a></div>
        <Comparison change={result.comparison} heading="Actual changes"/>
        <h3>Remaining findings</h3><Findings issues={result.id === review.active ? review.profile.issues : []}/>
      </section>}
      {activeGoal !== 'understand' && <section className="data-panel"><h2>What do you want to predict?</h2>
        <p>Confirm the column you want to protect while making improvements. Rules that learn from data will be saved for later.</p>
        <label className="data-field">Prediction column<select value={target} disabled={Boolean(busy)} onChange={event => setTarget(event.target.value)}>
          <option value="">Choose a column later</option>{review.profile.columns.map(item => <option key={item.name}>{item.name}</option>)}
        </select></label><button className="button" disabled={Boolean(busy) || (target === (review.target || '') && activeGoal === review.target_goal)} onClick={confirmTarget}>Confirm prediction goal</button>
        {review.target && <p>Confirmed: {review.target}</p>}
      </section>}
      <section className="data-panel"><h2>Review suggested improvements</h2>
        <p>{preferences.condition === 'clean' ? 'If your spreadsheet is ready, you can leave it as it is.' :
          preferences.experience === 'custom' ? 'Add individual improvements and choose their order.' : 'Start with a suggestion, then choose what to change.'} Each change requires your approval.</p>
        {review.duplicate_groups.length > 0 && <details><summary>See repeated record groups</summary>
          <p>These record numbers match across every column. The preview shows up to 20 groups and 50 records per group.</p>
          <ol>{review.duplicate_groups.map(group => <li key={group[0]}>Records {group.join(', ')}</li>)}</ol></details>}
        {!review.recommendations.length && <p>These checks found nothing to review. You can still add your own improvement.</p>}
        <ul className="data-list">{review.recommendations.map(item => <li key={item.id}>
          <strong>{item.columns.length > 0 ? item.columns.join(', ') + ' — ' : ''}{item.reason}</strong>
          <p>{item.count} affected {item.unit}. {item.action}</p>
          {item.suggested && <><p>{item.consequences}</p><button className="button" disabled={Boolean(busy) || state.operations.length >= 20 || state.operations.some(entry => entry.recommendation === item.id)}
            onClick={() => add(item.suggested, item.columns, item.id)}>Add {methods[item.suggested].toLowerCase()}</button></>}
          {item.issue === 'unusual' && <details><summary>See unusual values</summary><p>These values may be valid.</p>
            <ul className="data-list">{review.unusual_values?.[item.columns[0]]?.map(([row, value]) => <li key={row}>Record {row}: {String(value)}</li>)}</ul></details>}
        </li>)}</ul>
      </section>
      <section className="data-panel"><h2>Your plan</h2>
        <p>Improvements run from top to bottom. Leave an improvement out to keep those values as they are.</p>
        <label className="data-field">Add a custom improvement<select value="" disabled={Boolean(busy) || state.operations.length >= 20} onChange={event => {
          const method = event.target.value
          if (method) add(method, method === 'reorder' ? namesBefore(state.operations.length) : [])
        }}><option value="">Choose an improvement</option>{Object.entries(methods).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        {state.operations.map((entry, index) => {
          const suggestion = review.recommendations.find(item => item.id === entry.recommendation)
          return <OperationEditor key={entry.id} entry={entry} index={index} total={state.operations.length}
            names={namesBefore(index)} choices={suggestion ? [suggestion.suggested, ...suggestion.alternatives] : Object.keys(methods)}
            prediction={activeGoal !== 'understand'} hints={review.unusual_rows[entry.columns[0]]} disabled={Boolean(busy)}
            onChange={value => edit(state.operations.map((item, i) => index === i ? value : item))}
            onRemove={() => edit(state.operations.filter((_, i) => i !== index))} onMove={delta => move(index, delta)} onPreview={() => preview(entry)}/>
        })}
        <button className="button primary" disabled={Boolean(busy) || !state.operations.length} onClick={() => preview()}>
          Preview changes <ArrowRight size={16}/></button>
      </section>
      {previewData && <div tabIndex={-1} ref={previewHeading}><Comparison change={previewData} heading={single ? 'Preview of one improvement' : 'Preview your changes'}/>
        {single ? <p>Preview the combined plan before applying improvements.</p> :
          <section className="data-panel"><Approvals state={state} setFlag={(flag, value) => setState(current => ({ ...current, [flag]: value }))}/>
            <button className="button primary" disabled={Boolean(busy) || !canApply(state)} onClick={apply}>Apply approved changes</button></section>}
      </div>}
      <section className="data-panel" id="version-history"><h2>Versions and change history</h2>
        <ul className="data-list">{versions?.versions.map((item, index) => <li key={item.id}>
          <strong>{index === 0 ? 'Original worksheet' : 'Saved version ' + index}{item.active ? ' · Active' : ''}</strong>
          <p>{item.summary.rows} records · {item.summary.columns} columns · quality estimate {item.summary.quality} / 100</p>
          <div className="clean-inline"><button className="button" disabled={Boolean(busy)} onClick={() => inspect(item)}>Inspect {index === 0 ? 'original' : 'version ' + index}</button>
            {!item.active && <button className="button" disabled={Boolean(busy)} onClick={() => setRestore(item.id)}>Restore {index === 0 ? 'original' : 'version ' + index}</button>}
            <Link className="button" to={explore(item.id)}>Explore {index === 0 ? 'original' : 'version ' + index}</Link><Link className="button" to={explore(item.id).replace('/explore?', '/prepare?')}>Prepare this version</Link><a className="button" href={download(item, 'csv')}>CSV</a><a className="button" href={download(item, 'xlsx')}>XLSX</a></div>
          {restore === item.id && <div className="notice"><span>Make this version active? All saved versions will stay available.</span>
            <button className="button" disabled={Boolean(busy)} onClick={() => setRestore(null)}>Cancel</button>
            <button className="button primary" disabled={Boolean(busy)} onClick={restoreVersion}>Confirm restore</button></div>}
        </li>)}</ul>
        <details><summary>Show change history</summary>
          <ul className="data-list">{history.map((event, index) => <li key={event.timestamp + index}>
            <strong>{event.action === 'apply' ? 'Saved an approved plan' : event.action === 'restore' ? 'Restored an earlier version' : 'Updated prediction goal'}</strong>
            <p>{new Date(event.timestamp).toLocaleString()}</p>
            {event.comparison && <Comparison change={event.comparison} heading="Recorded changes"/>}
            <details><summary>Technical Details</summary><p>Source {event.source} · Result {event.result}</p></details>
          </li>)}</ul>{!history.length && <p>No changes yet.</p>}
        </details>
      </section>
      {view && <><section className="data-panel"><h2>Inspecting {view.version.parent ? 'saved version' : 'original worksheet'}</h2>
        <p>{view.version.active ? 'Active version' : 'Earlier version'} · quality estimate {view.profile.quality.overall} / 100</p>
        <Findings issues={view.profile.issues} technical/></section>
        <DataPreview page={view.page} busy={Boolean(busy)} onPage={offset => inspect(view.version, offset)}/></>}
      <Link className="button primary" to={explore(review.active)}>Explore active version</Link>
    </>}
  </section>
}
