import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { datasetRequest } from '../services/datasets'
import PreparationResults from '../components/PreparationResults'
import { readPreferences } from './workspaceChoices'
import { defaultMode, defaultRules, planPayload } from './preparationPlan'

const post = body => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const choices = {
  category_case: [['none','Keep original capitalization'],['lower','Use lowercase'],['upper','Use uppercase']],
  kind: [['auto','Decide from training values'],['numeric','Numbers'],['category','Categories']],
  imputation: [['auto','Use the suggested method'],['median','Middle value'],['mean','Average value'],['most_frequent','Most common value'],['constant','Fixed value'],['none','Leave missing']],
  encoding: [['onehot','Separate flags for categories'],['ordinal','Number the categories']],
  scaling: [['none','Keep the original scale'],['standard','Center and scale'],['minmax','Set to a common range'],['robust','Scale using the middle spread']],
}
const fieldLabels = { kind: 'Type of information', imputation: 'Missing information', encoding: 'Category format', scaling: 'Numerical scale', category_case: 'Category capitalization' }

function Select({ label, value, options, onChange }) {
  return <label className="data-field">{label}<select value={value} onChange={event => onChange(event.target.value)}>
    {options.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
  </select></label>
}

export default function PreparationWorkspace() {
  const { datasetId } = useParams()
  const [query, setQuery] = useSearchParams()
  return <Session key={datasetId + '?' + query} datasetId={datasetId} query={query} switchVersion={id => {
    const next = new URLSearchParams(query)
    next.set('version', id)
    setQuery(next)
  }}/>
}

function Session({ datasetId, query, switchVersion }) {
  const pref = (() => { try { return readPreferences(window.localStorage) } catch { return {} } })()
  const sheet = query.get('sheet')
  const requested = query.get('version')
  const args = new URLSearchParams(sheet ? { sheet } : {})
  const root = '/' + encodeURIComponent(datasetId)
  const [versions, setVersions] = useState([])
  const [guidance, setGuidance] = useState(null)
  const [rules, setRules] = useState([])
  const [report, setReport] = useState(null)
  const [saved, setSaved] = useState([])
  const [busy, setBusy] = useState('Opening your worksheet…')
  const [error, setError] = useState('')
  const [settings, setSettings] = useState({
    target: '', task: (query.get('goal') || pref.goal) === 'category' ? 'classification' : 'regression',
    mode: defaultMode(pref, requested), confirmed: false, test_fraction: '25', seed: '42',
    stratify: 'auto', group_column: '', exclude_missing_target: false, allow_high_cardinality: false,
  })
  const original = versions.find(version => !version.parent)
  const path = suffix => root + '/versions/' + guidance.version_id + '/preprocessing' + suffix + '?' + args

  useEffect(() => {
    const controller = new AbortController()
    async function open() {
      try {
        const list = await datasetRequest(root + '/versions?' + args, { signal: controller.signal })
        const original = list.versions.find(version => !version.parent)
        if (controller.signal.aborted) return
        setVersions(list.versions)
        const id = !requested || requested === 'original' ? original.id : requested
        const prefix = root + '/versions/' + id + '/preprocessing'
        const data = await datasetRequest(prefix + '/recommendations?' + args, { signal: controller.signal })
        if (controller.signal.aborted) return
        setGuidance(data); setRules(defaultRules(data))
        const current = list.versions.find(version => version.id === id)
        if (current?.target) setSettings(previous => ({ ...previous, target: current.target }))
        setSaved(await datasetRequest(prefix + '?' + args, { signal: controller.signal }))
      } catch (error) {
        if (!controller.signal.aborted) setError(error.message)
      } finally {
        if (!controller.signal.aborted) setBusy('')
      }
    }
    open()
    return () => controller.abort()
  }, [])

  function update(key, value) {
    setSettings(previous => ({ ...previous, [key]: value,
      ...(key === 'target' || key === 'task' ? { confirmed: false } : {}),
      ...(key === 'task' ? { stratify: 'auto' } : {}) }))
    setReport(null); setError('')
  }

  async function run(message, work) {
    setError(''); setBusy(message)
    try { await work() } catch (error) { setError(error.message) }
    finally { setBusy('') }
  }

  function submit(event) {
    event.preventDefault()
    setReport(null)
    return run('Preparing training and held-out records…', async () => {
      setReport(await datasetRequest(path(''), post(planPayload(settings, rules))))
      setSaved(await datasetRequest(path('')))
    })
  }

  const updateRule = (column, key, value) => {
    setRules(previous => previous.map(item => item.column === column ? { ...item, [key]: value, ...(key === 'kind' && value === 'numeric' ? { trim_categories: false, category_case: 'none' } : {}) } : item))
    setReport(null); setError('')
  }

  const versionOptions = versions.map((version, index) => [version.id, version.parent ? 'Saved version ' + index + (version.active ? ' · active' : '') : 'Original worksheet'])

  return <section className="workspace shell data-workspace overview prep-workspace">
    <Link className="button" to="/workspace/data"><ArrowLeft size={16}/> Back to spreadsheet</Link>
    <p className="eyebrow">Prepare for predictions</p><h1>Get your data ready to make predictions.</h1>
    <p className="section-lead">Choose the answer, keep a separate set of records, and see how your inputs will be prepared.</p>
    {versions.length > 0 && <Select label="Worksheet version" value={guidance?.version_id || requested || original.id}
      options={versionOptions} onChange={switchVersion}/>}
    {busy && <p className="notice" role="status">{busy}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {guidance && <>
      <p>{guidance.filename}{guidance.sheet ? ' · ' + guidance.sheet : ''} · {guidance.rows} records</p>
      <section className="data-panel"><h2>Check this worksheet's history</h2>
        <p>{guidance.audit.eligible ? 'Its recorded PipelineX history is eligible for this preview.' : 'This version cannot be used to prepare predictions.'}</p>
        <ul className="data-list">{guidance.audit.warnings.map(item => <li key={item}>{item}</li>)}</ul>
        {!guidance.audit.eligible && <button type="button" className="button primary" onClick={() => switchVersion(original.id)}>Use the original worksheet</button>}
        {guidance.audit.operations.length > 0 && <details><summary>Technical Details</summary><pre>{JSON.stringify(guidance.audit.operations, null, 2)}</pre></details>}
      </section>
      {guidance.audit.eligible && <form onSubmit={submit}><fieldset disabled={Boolean(busy)}>
        <section className="data-panel"><h2>Choose what you want to predict</h2>
          <Select label="What do you want to predict?" value={settings.target} options={[[ '', 'Choose the answer column'], ...guidance.columns.map(name => [name, name])]} onChange={v => update('target', v)}/>
          <Select label="What kind of answer do you expect?" value={settings.task} options={[[ 'regression', 'Predict a number'], ['classification', 'Predict a category']]} onChange={v => update('task', v)}/>
          <label className="prep-check"><input type="checkbox" checked={settings.confirmed} disabled={!settings.target} onChange={e => update('confirmed', e.target.checked)}/>I confirm the answer column and prediction type.</label>
          <label className="prep-check"><input type="checkbox" checked={settings.exclude_missing_target} onChange={e => update('exclude_missing_target', e.target.checked)}/>Leave records without an answer out of both sets.</label>
        </section>
        <section className="data-panel"><h2>Separate records for a fair check later</h2>
          <p>Training records define the preparation rules. Held-out records stay separate and use the same rules.</p>
          <Select label="Preparation mode" value={settings.mode} options={[[ 'raw', 'Original data'], ['clean','Already clean'], ['custom','Choose my own steps']]} onChange={v => update('mode', v)}/>
          <label className="data-field">Hold out this percent of records<input type="number" min="10" max="50" required value={settings.test_fraction} onChange={e => update('test_fraction', e.target.value)}/></label>
          <Select label="Keep records with the same value together" value={settings.group_column}
            options={[[ '', 'Only match duplicate inputs'], ...guidance.columns.filter(name => name !== settings.target).map(name => [name, name])]}
            onChange={v => update('group_column', v)}/>
          {settings.task === 'classification' && <Select label="Keep answer proportions similar" value={settings.stratify}
            options={[[ 'auto','When possible'], ['yes','Require every answer in both sets'], ['no','Do not balance categories']]} onChange={v => update('stratify', v)}/>}
          <details><summary>Advanced Settings</summary><label className="data-field">Repeatable split seed<input type="number" required min="0" max="4294967295" value={settings.seed} onChange={e => update('seed', e.target.value)}/></label></details>
        </section>
        <section className="data-panel"><h2>Choose and prepare inputs</h2>
          <p>Review identifiers, raw dates, and columns that may reveal the answer or be filled after the event. You can leave any column out.</p>
          <p>With 32 or more different training categories, separate flags can create many inputs and new categories may have no matching flag.</p>
          <label className="prep-check"><input type="checkbox" checked={settings.allow_high_cardinality} onChange={e => update('allow_high_cardinality', e.target.checked)}/>Allow a wide preview with many category flags.</label>
          <ul className="data-list">{rules.filter(rule => rule.column !== settings.target && rule.column !== settings.group_column).map(rule => {
            const idea = guidance.recommendations.find(item => item.column === rule.column)
            return <li key={rule.column}><label className="prep-check"><input type="checkbox" checked={rule.included} onChange={e => updateRule(rule.column, 'included', e.target.checked)}/>{rule.column}</label>
              <p>{idea.reason}</p>
              {idea.deferred_method && <p>A saved cleaning rule exists for this column. You can choose how to fill it here using training records.</p>}
              {rule.included && <details open={settings.mode === 'custom' ? true : undefined}><summary>Change how this input is prepared</summary>
                <div className="prep-controls">{Object.entries(choices).filter(([key]) =>
                  !(rule.kind === 'numeric' && ['encoding', 'category_case'].includes(key) || rule.kind === 'category' && key === 'scaling')).map(([key, opts]) =>
                  <Select key={key} label={fieldLabels[key]} value={rule[key]} options={opts}
                    onChange={v => updateRule(rule.column, key, v)}/>)}</div>
                {rule.kind !== 'numeric' && <label className="prep-check"><input type="checkbox" checked={rule.trim_categories}
                  onChange={e => updateRule(rule.column, 'trim_categories', e.target.checked)}/>Trim spaces around category text</label>}
                {rule.imputation === 'constant' && <label className="data-field">Fixed fill value<input value={rule.constant} onChange={e => updateRule(rule.column, 'constant', e.target.value)}/></label>}
              </details>}
            </li>
          })}</ul>
        </section>
        <button className="button primary" type="submit">Create preparation preview <ArrowRight size={16}/></button>
      </fieldset></form>}
      {report && <PreparationResults report={report} busy={Boolean(busy)} remove={() => run('Removing the saved preview…', async () => {
        await datasetRequest(path('/' + report.id), { method: 'DELETE' }); setReport(null); setSaved(await datasetRequest(path('')))
      })}/>}
      {saved.length > 0 && <section className="data-panel"><h2>Saved preparation previews</h2>
        <ul className="data-list">{saved.map(item => <li key={item.id}><button className="button" type="button" disabled={Boolean(busy)} onClick={() => run('Opening the saved preview…', async () =>
          setReport(await datasetRequest(path('/' + item.id))))}>{item.target} · {new Date(item.created_at).toLocaleString()}</button></li>)}</ul></section>}
    </>}
  </section>
}



