import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { Upload, ArrowRight } from 'lucide-react'
import DatasetOverview from '../components/DatasetOverview'
import { datasetRequest } from '../services/datasets'
import { readPreferences } from './workspaceChoices'

const activeDatasetKey = 'pipelinex.activeDataset.v1'

function rememberDataset(id) {
  try {
    if (id) window.sessionStorage.setItem(activeDatasetKey, id)
    else window.sessionStorage.removeItem(activeDatasetKey)
  } catch {
    // Setup still works when browser storage is unavailable.
  }
}

function currentGoal(state) {
  if (state?.goal) return state.goal
  try { return readPreferences(window.localStorage).goal || 'understand' } catch { return 'understand' }
}

export default function DatasetWorkspace() {
  const { state } = useLocation()
  const [params] = useSearchParams()
  const explicitProject = params.get('project')
  const explicitDataset = params.get('dataset')
  const project = explicitProject || sessionStorage.getItem('pipelinex.activeProject')
  const goal = currentGoal(state)
  const [limits, setLimits] = useState(null)
  const [file, setFile] = useState(null)
  const [dataset, setDataset] = useState(null)
  const [sheet, setSheet] = useState('')
  const [profile, setProfile] = useState(null)
  const [page, setPage] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const input = useRef(null)
  const overview = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    datasetRequest('/limits', { signal: controller.signal }).then(setLimits).catch(error => {
      if (error.name !== 'AbortError') setError(error.message)
    })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    setDataset(null);setProfile(null);setPage(null);setSheet('');setFile(null);setError('');setBusy('');setConfirmDelete(false)
    let id
    try {
      if (explicitProject) sessionStorage.setItem('pipelinex.activeProject',explicitProject)
      id = explicitDataset || (!explicitProject && window.sessionStorage.getItem(activeDatasetKey))
      if (explicitProject && !explicitDataset) rememberDataset(null)
    } catch { return }
    if (!id) return
    async function restore() {
      setBusy('Opening your saved workspace…')
      try {
        const item = await datasetRequest('/' + id, { signal: controller.signal })
        if(controller.signal.aborted)return
        rememberDataset(item.id)
        setDataset(item)
        setSheet(item.sheet || '')
        const saved = await datasetRequest('/' + id + '/profile', { signal: controller.signal })
        if(controller.signal.aborted)return
        setProfile(saved)
        setPage(saved.preview)
      } catch (error) {
        if(controller.signal.aborted)return
        if (error.status === 404 && error.message === 'This dataset was not found.') rememberDataset(null)
        else if (error.status !== 404 && error.name !== 'AbortError') setError(error.message)
      } finally {
        if (!controller.signal.aborted) setBusy('')
      }
    }
    restore()
    return () => controller.abort()
  }, [explicitProject, explicitDataset])

  useEffect(() => {
    if (profile) overview.current?.focus()
  }, [profile])

  function choose(candidate) {
    if (input.current) input.current.value = ''
    setError('')
    setFile(null)
    if (!candidate) return
    if (!/\.(csv|xlsx)$/i.test(candidate.name)) setError('Choose a CSV or XLSX file.')
    else if (!candidate.size) setError('This file is empty.')
    else if (limits && candidate.size > limits.max_bytes) setError('This file exceeds the upload limit.')
    else setFile(candidate)
  }

  async function run(label, operation) {
    setBusy(label)
    setError('')
    try { await operation() } catch (error) { setError(error.message) }
    finally { setBusy('') }
  }

  async function analyze(item, worksheet) {
    setBusy('Analyzing your spreadsheet…')
    const result = await datasetRequest('/' + item.id + '/profile', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ goal, sheet: worksheet || null }),
    })
    setProfile(result)
    setPage(result.preview)
  }

  function upload() {
    return run('Uploading your file…', async () => {
      const body = new FormData()
      body.append('file', file)
      const uploaded = await datasetRequest('?project_id=' + encodeURIComponent(project), { method: 'POST', body })
      rememberDataset(uploaded.id)
      setDataset(uploaded)
      setSheet(uploaded.sheet || '')
      setFile(null)
      if (uploaded.sheets.length <= 1) await analyze(uploaded, uploaded.sheet)
    })
  }

  function remove() {
    return run('Removing the saved file…', async () => {
      await datasetRequest('/' + dataset.id, { method: 'DELETE' })
      rememberDataset(null)
      setDataset(null)
      setProfile(null)
      setPage(null)
      setSheet('')
      setConfirmDelete(false)
    })
  }

  if (!project && !dataset) return <section className="shell workspace"><h1>Choose a project</h1><Link className="button primary" to="/projects">My projects</Link></section>
  return <section className={'shell workspace data-workspace' + (profile ? ' overview' : '')}>
    <p className="eyebrow">Understand your data</p>
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {profile ? <div><DatasetOverview key={JSON.stringify([profile.dataset.id, profile.dataset.sheet, goal])} headingRef={overview} profile={profile} page={page} goal={goal} busy={Boolean(busy)}
      onPage={offset => run('Loading records…', async () => setPage(await datasetRequest('/' + dataset.id + '/preview?offset=' + offset + '&limit=' + page.limit)))}/></div> : <>
      <h1>Let's start with your data.</h1>
      <p className="section-lead">Choose a spreadsheet with column names in the first row. PipelineX keeps your original file unchanged.</p>
      {!dataset ? <div className="drop-area" onDragOver={event => event.preventDefault()} onDrop={event => {
        event.preventDefault()
        if (!busy) choose(event.dataTransfer.files[0])
      }}>
        <Upload size={24} aria-hidden="true"/>
        <p>{file ? file.name : 'Drop a spreadsheet here'}</p>
        <p>CSV or XLSX{limits ? ' · up to ' + limits.max_bytes / 1_000_000 + ' MB' : ''}</p>
        <input ref={input} aria-label="Choose spreadsheet" className="sr-only" type="file" accept=".csv,.xlsx" tabIndex={-1} onChange={event => choose(event.target.files[0])}/>
        <div className="actions"><button className="button" disabled={Boolean(busy)} onClick={() => input.current.click()}>Browse files</button>
          {file && <button className="button" disabled={Boolean(busy)} onClick={() => choose(null)}>Remove selection</button>}</div>
      </div> : <p className="section-lead">{dataset.filename}</p>}
      {!dataset && file && <button className="button primary" disabled={Boolean(busy)} onClick={upload}>{error ? 'Retry upload' : 'Upload and analyze'} <ArrowRight size={17}/></button>}
    </>}
    {dataset?.sheets.length > 1 && <label className="data-field">Worksheet<select disabled={Boolean(busy)} value={sheet} onChange={event => setSheet(event.target.value)}>
      <option value="">Choose a worksheet</option>{dataset.sheets.map(name => <option key={name}>{name}</option>)}
    </select></label>}
    {dataset && (!profile || (dataset.sheets.length > 1 && sheet !== profile.dataset.sheet)) && <button className="button primary" disabled={Boolean(busy) || (dataset.sheets.length > 1 && !sheet)}
      onClick={() => run('Analyzing your spreadsheet…', () => analyze(dataset, sheet))}>{error ? 'Retry analysis' : 'Analyze worksheet'}</button>}
    <div className="workspace-actions"><Link className="button" to={project ? '/workspace?project='+project : '/workspace'}>Back to setup</Link>
      {dataset && !confirmDelete && <button className="button" disabled={Boolean(busy)} onClick={() => setConfirmDelete(true)}>Remove saved dataset</button>}</div>
    {confirmDelete && <div className="data-panel"><p>Remove the local copy and its saved analysis? The file on your computer will stay where it is.</p>
      <div className="workspace-actions"><button className="button" disabled={Boolean(busy)} onClick={() => setConfirmDelete(false)}>Keep file</button>
        <button className="button" disabled={Boolean(busy)} onClick={remove}>Remove file and analysis</button></div></div>}
  </section>
}




