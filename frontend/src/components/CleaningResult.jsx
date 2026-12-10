import { comparisonRows, methods } from '../pages/cleaningPlan'

function showValue(value) {
  if (value === null) return 'Missing'
  if (value === '') return 'Empty text'
  return String(value)
}

export function Comparison({ change, heading }) {
  return <section className="data-panel clean-comparison">
    <h2>{heading}</h2>
    <p>The quality estimate measures information present and distinct records. It cannot tell whether values are correct or predict model performance.</p>
    <div className="data-table" tabIndex={0} role="region" aria-label="Before and after comparison">
      <table><thead><tr><th scope="col">Measure</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
        <tbody>{comparisonRows(change).map(([title, before, after]) => <tr key={title}>
          <th scope="row">{title}</th><td>{before}</td><td>{after}</td></tr>)}</tbody>
      </table>
    </div>
    <p>{change.changed_cells} changed entries · {change.removed_rows} removed records</p>
    {change.removed_record_examples?.length > 0 && <p>Example removed record numbers: {change.removed_record_examples.join(', ')}.</p>}
    {change.removed_columns.length > 0 && <p>Removed columns: {change.removed_columns.join(', ')}.</p>}
    {Object.keys(change.renamed_columns || {}).length > 0 && <p>Renamed columns: {Object.entries(change.renamed_columns).map(([old, name]) => old + ' → ' + name).join(', ')}.</p>}
    {change.reordered && <p>The column order changes.</p>}
    {change.effects.length > 0 && <ol className="data-list">{change.effects.map((item, index) => <li key={index}>
      <strong>{methods[item.method]}</strong>{item.columns.length ? ' · ' + item.columns.join(', ') : ''}
      <p>{item.changed_cells} changed entries · {item.removed_rows} removed records
        {item.before_columns !== item.after_columns ? ' · ' + (item.before_columns - item.after_columns) + ' removed columns' : ''}</p>
      {item.repeated_groups?.length > 0 && <details><summary>Example matching groups</summary>
        <ul>{item.repeated_groups.map(group => <li key={group[0]}>Records {group.join(', ')}</li>)}</ul></details>}
      {item.failed > 0 && <p>{item.failed} entries kept their original values. Example record numbers: {item.failed_rows.join(', ')}.</p>}
      <details><summary>Technical Details</summary><pre>{JSON.stringify({ method: item.method, ...item.parameters }, null, 2)}</pre></details>
    </li>)}</ol>}
    {change.warnings.length > 0 && <ul className="data-list">{change.warnings.map(item => <li key={item}>{item}</li>)}</ul>}
    {change.examples.length > 0 && <details open><summary>Example changed values</summary>
      <ul className="data-list">{change.examples.map(item => <li key={JSON.stringify([item.column,item.row])}>
        <strong>{item.column} · Record {item.row}</strong><p className="clean-values">{showValue(item.before)} → {showValue(item.after)}</p>
      </li>)}</ul></details>}
    {change.deferred.length > 0 && <><h3>Saved for model preparation</h3>
      <p>These rules leave the spreadsheet values as they are. They will learn from training data later.</p>
      <ul className="data-list">{change.deferred.map((item, i) => <li key={i}>{methods[item.method]} · {item.columns.join(', ')}</li>)}</ul></>}
  </section>
}

export function Approvals({ state, setFlag }) {
  return <fieldset className="clean-approvals">
    <legend>Review and approve</legend>
    <label><input type="checkbox" checked={state.approved} onChange={event => setFlag('approved', event.target.checked)}/>I approve this preview.</label>
    {state.preview.requires_removal && <label><input type="checkbox" checked={state.confirm_removal} onChange={event => setFlag('confirm_removal', event.target.checked)}/>I confirm the record matching and any removal shown above.</label>}
    {state.preview.requires_target && <label><input type="checkbox" checked={state.confirm_target} onChange={event => setFlag('confirm_target', event.target.checked)}/>I reconfirm my prediction goal and approve changing its column. If removed, I’ll choose a new one later.</label>}
  </fieldset>
}


