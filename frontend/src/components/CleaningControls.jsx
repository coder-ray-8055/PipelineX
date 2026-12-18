import { dateFormats, learned, methods, multiMethods, rowsMethods, valueMethods } from '../pages/cleaningPlan'

function ValueInput({ title, value, update, booleanOnly = false }) {
  return <fieldset className="clean-value">
    <legend>{title}</legend>
    <label>Value type<select value={booleanOnly && !['true', 'false'].includes(value.type) ? 'false' : value.type}
      onChange={event => update({ ...value, type: event.target.value })}>
      {!booleanOnly && <><option value="text">Text</option><option value="number">Number</option></>}
      <option value="true">True</option><option value="false">False</option>
    </select></label>
    {!booleanOnly && ['number', 'text'].includes(value.type) && <label>Value<input value={value.text}
      onChange={event => update({ ...value, text: event.target.value })} maxLength={16384}/></label>}
  </fieldset>
}

function DateFormat({ label, value, update }) {
  return <label className="data-field">{label}<select value={value} onChange={event => update(event.target.value)}>
    <option value="">Choose a format</option>{Object.entries(dateFormats).map(([id, name]) => <option value={id} key={id}>{name}</option>)}
  </select></label>
}

export function OperationEditor({ entry, index, total, names, choices, prediction, hints, onChange, onRemove, onMove, onPreview, disabled }) {
  const { method, columns } = entry
  const change = (name, value) => onChange({ ...entry, [name]: value })
  const exact = method.startsWith('duplicate_')
  const controls = rowsMethods.has(method) || valueMethods.has(method)
  const available = [...new Set([...names, ...columns])]
  return <fieldset className="data-panel clean-operation" disabled={disabled}>
    <legend>Improvement {index + 1}</legend>
    <label className="data-field">Method<select value={method} onChange={event => {
      const next = event.target.value
      onChange({ ...entry, method: next, columns: next.startsWith('duplicate_') ? [] : next === 'reorder' ? names : columns.length ? columns.slice(0, 1) : [] })
    }}>
      {choices.map(value => <option key={value} value={value}>{methods[value]}</option>)}
    </select></label>
    {exact && <p>Leave every column unchecked to match complete records. Matching selected columns can group records that differ elsewhere.</p>}
    {method === 'reorder' ? <ol className="data-list">{columns.map((name, i) => <li key={name} className="clean-inline">
      <span>{name}</span><button className="button" type="button" disabled={i === 0} aria-label={'Move ' + name + ' earlier'} onClick={() => {
        const ordered = [...columns]; [ordered[i - 1], ordered[i]] = [ordered[i], ordered[i - 1]]; change('columns', ordered)
      }}>Move earlier</button>
    </li>)}</ol> : multiMethods.has(method) ? <details open={!exact}><summary>{exact ? 'Choose columns to match (optional)' : 'Choose columns'}</summary>
      <div className="clean-options">{available.map(name => <label key={name}><input type="checkbox" checked={columns.includes(name)}
        onChange={event => change('columns', event.target.checked ? [...columns, name] : columns.filter(item => item !== name))}/>{name}</label>)}</div>
    </details> : <label className="data-field">Column<select value={columns[0] || ''} onChange={event => change('columns', event.target.value ? [event.target.value] : [])}>
      <option value="">Choose a column</option>{available.map(name => <option key={name}>{name}</option>)}
    </select></label>}
    {prediction && learned.has(method) && <p className="notice">This rule will be saved for model preparation. It will learn values from training data later. Confirm your prediction column before previewing.</p>}
    {controls && <div className="clean-options">
      {rowsMethods.has(method) && <label>Record numbers<input value={entry.rows} placeholder="Example: 3, 8" onChange={event => change('rows', event.target.value)}/></label>}
      {valueMethods.has(method) && <ValueInput title="Replacement value" value={entry.value} update={value => change('value', value)}/>}
      {method.includes('unusual') && <p>Flagged record numbers in the current version: {hints?.join(', ') || 'none for this column'}. Earlier improvements in this plan can change which values are flagged.</p>}
    </div>}
    {method === 'rename' && <label className="data-field">New column name<input value={entry.name} onChange={event => change('name', event.target.value)}/></label>}
    {method === 'fixed_limits' && <div className="clean-options">{[['minimum','Lower limit'],['maximum','Upper limit']].map(([key,label]) =>
      <label key={key}>{label}<input type="number" step="any" value={entry[key]} onChange={event => change(key, event.target.value)}/></label>)}</div>}
    {(method === 'parse_date' || method === 'format_date') && <DateFormat label="Current date format" value={entry.input_format} update={value => change('input_format', value)}/>}
    {method === 'format_date' && <DateFormat label="New date format" value={entry.output_format} update={value => change('output_format', value)}/>}
    {(method === 'replace_categories' || method === 'to_boolean') && <div className="clean-options">
      {entry.replacements.map((pair, i) => <div className="clean-inline" key={i}>
        {['source', 'value'].map(key => <ValueInput key={key} title={key === 'source' ? 'Original value' : 'New value'}
          value={pair[key]} booleanOnly={key === 'value' && method === 'to_boolean'}
          update={value => change('replacements', entry.replacements.map((p, j) => i === j ? { ...p, [key]: value } : p))}/>)}
        {entry.replacements.length > 1 && <button className="button" type="button" onClick={() => change('replacements', entry.replacements.filter((_, j) => i !== j))}>Remove mapping {i + 1}</button>}
      </div>)}
      <button className="button" type="button" disabled={entry.replacements.length >= 100} onClick={() => change('replacements', [...entry.replacements, { source: { type: 'text', text: '' }, value: { type: 'text', text: '' } }])}>Add a value mapping</button>
    </div>}
    <div className="clean-inline">
      {onPreview && <button className="button" type="button" onClick={onPreview}>Preview just this improvement</button>}
      <button className="button" type="button" disabled={index === 0} onClick={() => onMove(-1)}>Move earlier</button>
      <button className="button" type="button" disabled={index + 1 === total} onClick={() => onMove(1)}>Move later</button>
      <button className="button" type="button" onClick={onRemove}>Skip improvement</button>
    </div>
  </fieldset>
}

