import { useState } from 'react'
import { Link } from 'react-router-dom'
import { datasetRequest } from '../services/datasets'

const roles = {
  number: 'Numerical information', category: 'Categories', date: 'Dates and times',
  boolean: 'Yes or no values', identifier: 'Record identifiers', free_text: 'Free text',
  unknown: 'Unknown or mixed information',
}
const numericLabels = {
  minimum: 'Smallest', maximum: 'Largest', mean: 'Average', median: 'Middle value',
  standard_deviation: 'Standard deviation', q1: 'Lower quartile', q3: 'Upper quartile', skewness: 'Skewness',
}
const format = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 8 })
const display = value => typeof value === 'number' ? format.format(value) : value === null ? 'Unavailable' : String(value)

export function Facts({ entries }) {
  return <dl className="data-facts">{entries.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}

export function Findings({ issues, technical = false }) {
  if (!issues.length) return <p>No issues were found by these checks.</p>
  return <ul className="data-list">{issues.map(item => <li key={item.type + JSON.stringify(item.columns)}>
    <strong>{item.explanation}</strong>
    <p>{item.columns.length ? item.columns.join(', ') + ' · ' : ''}{item.count} affected {item.type === 'repeated' ? 'records' : 'entries'} · {item.severity === 'high' ? 'High priority' : item.severity === 'info' ? 'For your information' : 'Worth reviewing'}</p>
    {technical && Object.keys(item.details).length > 0 && <details><summary>Technical Details</summary><pre>{JSON.stringify(item.details, null, 2)}</pre></details>}
  </li>)}</ul>
}

function ColumnExplorer({ profile }) {
  const [index, setIndex] = useState(0)
  const column = profile.columns[index]
  return <section className="data-panel" aria-labelledby="columns-heading">
    <h2 id="columns-heading">Explore a column</h2>
    <label className="data-field">Choose a column<select value={index} onChange={event => setIndex(Number(event.target.value))}>
      {profile.columns.map((item, i) => <option value={i} key={item.name}>{item.name}</option>)}
    </select></label>
    <Facts entries={[[ 'Type of information', roles[column.role]], ['Missing information', column.missing + ' (' + column.missing_percent + '%)'], ['Different values', column.unique]]}/>
    <p><strong>Suggested role</strong> — {column.reason}</p>
    {column.examples.length > 0 && <p><strong>Example values</strong> — {column.examples.map(display).join(', ')}</p>}
    {column.frequent.length > 0 && <><h3>Common values</h3><ul className="data-list">{column.frequent.map((item, i) => <li key={i}>{display(item.value)} · {item.count} entries</li>)}</ul></>}
    {column.numeric && <><h3>A closer look at your numbers</h3><Facts entries={['minimum','maximum','mean','median'].map(key => [numericLabels[key], display(column.numeric[key])])}/></>}
    <h3>Things to review</h3>
    <Findings issues={profile.issues.filter(item => item.columns.includes(column.name))} technical/>
    <details><summary>Technical Details</summary>
      <p>Read from the file as {column.parsed_type}. {column.non_missing} filled entries. {column.constant ? 'All filled entries have the same value.' : ''} {column.high_cardinality ? 'At least 20 distinct values and at least 80% of filled entries are distinct.' : ''}</p>
      {column.numeric && <Facts entries={Object.entries(column.numeric).map(([key, value]) => [numericLabels[key], display(value)])}/>}
    </details>
  </section>
}

export function DataPreview({ page, onPage, busy }) {
  return <section className="data-panel" aria-labelledby="preview-heading">
    <h2 id="preview-heading">Preview your data</h2>
    <p>Scroll across the table to see more columns. Empty entries are marked “Missing.”</p>
    <div className="data-table" role="region" aria-label="Scrollable data preview" tabIndex={0}>
      <table><thead><tr><th scope="col">Record</th>{page.columns.map(name => <th scope="col" key={name}>{name}</th>)}</tr></thead>
        <tbody>{page.rows.map((row, i) => <tr key={page.offset + i}><th scope="row">{page.offset + i + 1}</th>
          {row.map((value, j) => <td key={j}>{value === null ? <em>Missing</em> : String(value)}</td>)}</tr>)}</tbody>
      </table>
    </div>
    <div className="workspace-actions"><button className="button" disabled={busy || page.offset === 0} onClick={() => onPage(Math.max(0, page.offset - page.limit))}>Previous</button>
      <span aria-live="polite">{page.offset + 1}–{page.offset + page.rows.length} of {page.total}</span>
      <button className="button" disabled={busy || page.offset + page.limit >= page.total} onClick={() => onPage(page.offset + page.limit)}>Next</button></div>
  </section>
}

export default function DatasetOverview({ profile, page, onPage, busy, goal, headingRef }) {
  const [target, setTarget] = useState('')
  const [confirmed, setConfirmed] = useState('')
  const [confirming, setConfirming] = useState(false)
  const [targetError, setTargetError] = useState('')
  const query = new URLSearchParams({ goal, ...(profile.dataset.sheet ? { sheet: profile.dataset.sheet } : {}) })
  const root = '/' + profile.dataset.id
  const improve = '/workspace/data' + root + '/improve?' + query
  async function confirmTarget() {
    setConfirming(true)
    setTargetError('')
    try {
      const review = await datasetRequest(root + '/cleaning/recommendations?' + query)
      await datasetRequest(root + '/cleaning/target', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sheet: review.sheet, source_version: review.active, column: target, goal }) })
      setConfirmed(target)
    } catch (error) {
      setTargetError(error.message)
    } finally {
      setConfirming(false)
    }
  }
  const { quality } = profile
  return <>
    <h1 tabIndex={-1} ref={headingRef}>Here's what we found.</h1>
    <p className="section-lead">{profile.dataset.filename}{profile.dataset.sheet ? ' · ' + profile.dataset.sheet : ''}</p>
    <Link className="button" to={'/workspace/data'+root+'/pipelines?'+query}>Build a workflow</Link>
    <Facts entries={[
      ['Records', profile.rows], ['Columns', profile.column_count],
      ['Missing information', profile.missing_cells + ' entries (' + profile.missing_percent + '%)'],
      ['Repeated records', profile.repeated_rows],
    ]}/>
    <section className="data-panel" aria-labelledby="quality-heading">
      <h2 id="quality-heading">Check data quality</h2>
      <p className="data-score">{quality.overall} <span>/ 100</span></p><p>{quality.explanation}</p>
      <Facts entries={Object.entries(quality.dimensions).map(([name, value]) => [name === 'completeness' ? 'Information present' : 'Distinct records', value + '%'])}/>
      <p><strong>Checks unavailable</strong> — Correctness and format consistency require rules for your data.</p>
      <details><summary>Technical Details</summary>
        <p>{profile.total_cells} cells · {profile.dataset.size_bytes} file bytes · about {profile.memory_bytes} bytes in memory.</p>
        <p>Applied weights: {Object.entries(quality.weights).map(([key, value]) => key + ' ' + format.format(100 * value) + '%').join(', ')}.</p>
        <p>{Object.entries(profile.dataset.parser).map(([key, value]) => key + ': ' + JSON.stringify(value)).join(' · ')}</p>
      </details>
    </section>
    <section className="data-panel"><h2>Types of information</h2><Facts entries={Object.entries(profile.type_counts).map(([type, count]) => [roles[type], count])}/></section>
    <DataPreview page={page} onPage={onPage} busy={busy}/>
    <ColumnExplorer key={profile.dataset.id + ':' + profile.dataset.sheet} profile={profile}/>
    <section className="data-panel"><h2>Things to review</h2><Findings issues={profile.issues} technical/></section>
    <section className="data-panel"><h2>Recommended next actions</h2>
      {profile.recommendations.length ? <ul className="data-list">{profile.recommendations.map(item => <li key={item.issue + JSON.stringify(item.columns)}>{item.columns.length > 0 && <strong>{item.columns.join(', ')} — </strong>}{item.action}</li>)}</ul> : <p>No problems were flagged by these checks. Compare the preview with your source to make sure it matches your expectations.</p>}
      {goal !== 'understand' && <><h3>What do you want to predict?</h3>
        {profile.suggestions.length ? <ul className="data-list">{profile.suggestions.map(item => <li key={item.column}><strong>{item.column}</strong> — {item.reason}</li>)}</ul> : <p>These checks did not find a clear suggestion. You can still choose a column you know is relevant.</p>}
        <label className="data-field">Column to predict<select value={target} disabled={confirming} onChange={event => { setTarget(event.target.value); setConfirmed('') }}>
          <option value="">Choose a column</option>{profile.columns.map(item => <option key={item.name}>{item.name}</option>)}
        </select></label>
        <button className="button" disabled={confirming || !target || target === confirmed} onClick={confirmTarget}>Confirm column</button>
        {targetError && <p role="alert" className="error">{targetError}</p>}
        {confirmed && <p role="status">You confirmed {confirmed} as the prediction column. Model building comes in a later phase.</p>}
      </>}
      <p>Review suggested fixes and preview the changes before deciding whether to apply them.</p><div className="clean-inline"><Link className="button" to={improve}>Improve your data</Link><Link className="button primary" to={'/workspace/data' + root + '/explore?' + query + '&version=original'}>Explore your data</Link><Link className="button" to={'/workspace/data' + root + '/prepare?' + query + '&version=original'}>Prepare for predictions</Link></div>
    </section>
  </>
}
