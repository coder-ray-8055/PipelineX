import { useEffect, useReducer, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight } from 'lucide-react'

import { datasetRequest, datasetUrl } from '../services/datasets'
import ExplorationChart, { formatValue } from '../components/ExplorationChart'
import ExplorationForm from '../components/ExplorationForm'
import { Facts } from '../components/DatasetOverview'
import { chartKinds, evidenceLines, formPayload, initialChart, selectedChart, transition, versionFor } from './explorationState'

const jsonPost = body => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const typeLabels = { number: 'Numerical', category: 'Categories', date: 'Dates', boolean: 'Yes or no',
  identifier: 'Record labels', free_text: 'Free text', unknown: 'Mixed or unknown' }

export function ExplorationWorkspace() {
  const { datasetId } = useParams()
  const [search, updateSearch] = useSearchParams()
  const sheet = search.get('sheet')
  const requested = search.get('version')
  const goal = ['number', 'category'].includes(search.get('goal')) ? search.get('goal') : 'understand'
  return <ExplorationSession key={JSON.stringify([datasetId, sheet, requested, goal])}
    datasetId={datasetId} sheet={sheet} requested={requested} goal={goal}
    switchVersion={id => {
      const next = new URLSearchParams(search)
      next.set('version', id)
      updateSearch(next)
    }}/>
}

function ExplorationSession({ datasetId, sheet, requested, goal, switchVersion }) {
  const root = '/' + encodeURIComponent(datasetId)
  const query = new URLSearchParams(sheet === null ? {} : { sheet })
  const [versions, setVersions] = useState(null)
  const [state, dispatch] = useReducer(transition, { status: 'loading', version: null, data: null, error: '' })
  const [selected, setSelected] = useState('')
  const [custom, setCustom] = useState(null)
  const [customBusy, setCustomBusy] = useState(false)
  const [customError, setCustomError] = useState('')
  const [form, setForm] = useState(initialChart)
  const [retry, setRetry] = useState(0)
  const [minimum, setMinimum] = useState('4')
  const [appliedMinimum, setAppliedMinimum] = useState(4)
  const chartFocus = useRef(false)
  const customRequest = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    let id = null
    dispatch({ type: 'loading', version: id })
    setCustom(null); setSelected(''); setCustomError(''); setCustomBusy(false)
    customRequest.current?.abort()
    async function load() {
      try {
        const list = await datasetRequest(root + '/versions?' + query, { signal: controller.signal })
        if (controller.signal.aborted) return
        setVersions(list)
        id = versionFor(list, requested)
        if (!id) throw Error('That worksheet version is no longer available. Choose another version.')
        dispatch({ type: 'loading', version: id })
        const data = await datasetRequest(root + '/versions/' + id + '/eda?' + query,
          { ...jsonPost({ goal, min_pairs: appliedMinimum }), signal: controller.signal })
        if (!controller.signal.aborted) dispatch({ type: 'loaded', version: id, data })
      } catch (error) {
        if (!controller.signal.aborted) dispatch({ type: 'failed', version: id || null, error: error.message })
      }
    }
    load()
    return () => { controller.abort(); customRequest.current?.abort() }
  }, [retry, appliedMinimum])

  const data = state.data
  const chart = custom || (data && selectedChart(data.charts, selected))
  const scopeUrl = data ? root + '/versions/' + data.version_id + '/eda' : ''
  const args = new URLSearchParams(query)
  if (data) args.set('analysis_id', data.id)
  const activeVersion = versions?.versions.find(item => item.id === state.version)

  function reveal(id) {
    chartFocus.current = true
    setCustom(null)
    setSelected(id)
    if (chart?.id === id) focusChart()
  }

  function focusChart() {
    const target = document.getElementById('exploration-chart')
    if (!target) return
    target.focus({ preventScroll: true })
    target.scrollIntoView({ block: 'start' })
    chartFocus.current = false
  }

  useEffect(() => {
    if (chartFocus.current && chart) focusChart()
  }, [chart?.id])

  async function createChart() {
    setCustomError('')
    let config
    try { config = formPayload(form, data) } catch (error) { setCustomError(error.message); return }
    customRequest.current?.abort()
    const controller = new AbortController()
    customRequest.current = controller
    setCustomBusy(true)
    try {
      const result = await datasetRequest(scopeUrl + '/charts?' + args, { ...jsonPost(config), signal: controller.signal })
      chartFocus.current = true
      setCustom(result)
      if (chart?.id === result.id) focusChart()
    } catch (error) {
      if (!controller.signal.aborted) setCustomError(error.message)
    } finally {
      if (!controller.signal.aborted) setCustomBusy(false)
    }
  }

  const versionLabel = (item, index) => item.parent === null ? 'Original worksheet'
    : item.active ? 'Improved data · Active cleaning version' : 'Earlier saved version ' + index

  return <section className="shell workspace data-workspace overview eda-workspace">
    <div className="clean-inline"><Link className="button" to="/workspace/data"><ArrowLeft size={16}/> Back to spreadsheet</Link>
      <Link className="button" to={'/workspace/data' + root + '/improve?' + new URLSearchParams({ ...Object.fromEntries(query), goal })}>Improve your data</Link></div>
    <p className="eyebrow">Explore your data</p>
    <h1>Discover the story behind your data.</h1>
    <p className="section-lead">Explore patterns, compare information, and find meaningful relationships.</p>
    {versions && <label className="data-field">Worksheet version<select value={activeVersion?.id || ''}
      onChange={event => switchVersion(event.target.value)}>
      {!activeVersion && <option value="" disabled>Choose a version</option>}
      {versions.versions.map((item, index) => <option key={item.id} value={item.id}>{versionLabel(item,index)}</option>)}
    </select></label>}
    {state.status === 'loading' && <p className="notice" role="status">Analyzing the selected worksheet version…</p>}
    {state.status === 'error' && <><p className="error" role="alert">{state.error}</p>
      <button className="button" onClick={() => setRetry(retry + 1)}>Retry analysis</button></>}
    {data && <>
      <p className="section-lead">{data.dataset_name}{data.sheet ? ' · ' + data.sheet : ''} · {versionLabel(activeVersion, versions.versions.indexOf(activeVersion))}</p>
      <Facts entries={[[ 'Records', data.rows], ['Columns', data.columns], ['Records with missing information', data.missing_records],
        ['Types of information', Object.entries(data.types).map(([type, count]) => typeLabels[type] + ' ' + count).join(' · ')]]}/>
      {data.issue_count > 0 && <p className="notice">This version has {data.issue_count} findings to review. You can still explore it. Missing values can change which records each chart uses.</p>}
      {data.protected_columns.length > 0 && <p className="notice">Prediction comparisons are held back for {data.protected_columns.join(', ')} until data can be separated for training and testing.</p>}
      <section className="data-panel">
        <h2>What stands out</h2>
        {data.insights.length === 0 ? <p>There are no automatic findings for this version. You can still choose a column below.</p> :
          <ul className="data-list">{data.insights.map(insight => <li key={insight.id}>
            <h3>{insight.title}</h3><p>{insight.explanation}</p>
            <Facts entries={evidenceLines(insight, formatValue)}/>
            <p>{insight.observations} observations · {insight.limitation}</p>
            {insight.chart_id && <button className="button" onClick={() => reveal(insight.chart_id)}>View related chart <ArrowRight size={16}/></button>}
          </li>)}</ul>}
      </section>
      <section className="data-panel">
        <h2>Recommended charts</h2>
        {data.recommendations.length === 0 ? <p>No automatic charts were suggested. Choose your own settings below.</p> : <ul className="data-list">
          {data.recommendations.map(item => <li key={item.id}><button className="button" onClick={() => reveal(item.id)}>
            {chartKinds[item.config.kind]}{item.config.columns.length > 0 && ' · ' + item.config.columns.slice(0, 2).join(' / ')}
          </button><p>{item.reason}</p></li>)}</ul>}
        {data.numerical.length === 0 && <p>There are no suitable numerical columns in this version.</p>}
        {data.categorical.length === 0 && <p>There are no suitable category columns in this version.</p>}
      </section>
      {chart && <ExplorationChart key={chart.id} chart={chart}
        download={(id, format) => datasetUrl(scopeUrl + '/charts/' + id + '/download?' + args + '&format=' + format)}/>}
      <ExplorationForm analysis={data} form={form} setForm={value => { setForm(value); setCustomError('') }}
        submit={createChart} busy={customBusy} error={customError}/>
      {customBusy && <p className="notice" role="status">Calculating chart values…</p>}
      <section className="data-panel"><h2>About this exploration</h2>
        {data.limitations.map(note => <p key={note}>{note}</p>)}
        <details><summary>Technical Details and analysis settings</summary>
          <p>Engine {data.engine_version} · Created {new Date(data.created_at).toLocaleString()} · Dataset version {data.version_id}</p>
          <form onSubmit={event => {
            event.preventDefault()
            const value = Number(minimum)
            if (value !== appliedMinimum) setAppliedMinimum(value)
          }}><label className="data-field">Minimum complete pairs<input type="number" min="3" max="100000" required
            value={minimum} onChange={event => setMinimum(event.target.value)}/></label>
            <button className="button">Refresh relationship settings</button></form>
        </details>
      </section>
      <p className="notice">{goal === 'understand' ? 'You can download any available chart and come back to explore another version.' :
        'You can now prepare this worksheet for predictions. The preparation step checks the version before separating records.'}</p>
      <Link className="button primary" to={'/workspace/data' + root + '/prepare?' + new URLSearchParams({ ...Object.fromEntries(query), version: data.version_id, goal })}>Prepare for predictions</Link>
    </>}
  </section>
}
