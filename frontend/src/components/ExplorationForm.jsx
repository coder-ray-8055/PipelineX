import { aggregate, chartKinds, initialChart } from '../pages/explorationState'

function Select({ label, value, change, options, empty }) {
  return <label className="data-field">{label}<select value={value} onChange={event => change(event.target.value)}>
    {empty && <option value="">{empty}</option>}{options.map(([id, label]) => <option value={id} key={id}>{label}</option>)}
  </select></label>
}
const names = list => list.map(name => [name, name])

export default function ExplorationForm({ analysis, form, setForm, submit, busy, error }) {
  const kind = form.kind
  const change = (name, value) => setForm({ ...form, [name]: value })
  const all = analysis.column_names
  const first = kind === 'bar' ? [...analysis.categorical, ...analysis.identifiers] : kind === 'group' ? analysis.categorical
    : kind === 'time' ? [...new Set([...analysis.dates, ...all])] : analysis.numerical
  const option = kind === 'histogram' ? ['bins', 'Number of intervals', analysis.limits.bins]
    : kind === 'bar' ? ['top_n', 'Categories to show', analysis.limits.categories]
      : kind === 'group' ? ['top_n', 'Groups to show', analysis.limits.groups] : null
  return <form className="data-panel" onSubmit={event => { event.preventDefault(); submit() }}>
    <h2>Explore specific information</h2>
    <fieldset disabled={busy} className="eda-form">
      <Select label="How would you like to see the results?" value={kind} options={Object.entries(chartKinds)}
        change={kind => setForm({ ...initialChart, kind })}/>
      {kind !== 'missing' && kind !== 'heatmap' && <Select label="What information would you like to explore?" value={form.first}
        change={value => change('first', value)} options={names(first)} empty="Choose a column"/>}
      {['scatter', 'group', 'time'].includes(kind) && <Select label="Second column" value={form.second}
        options={names(analysis.numerical.filter(name => name !== form.first))} change={value => change('second', value)}
        empty={kind === 'time' ? 'Count records only' : 'Choose a numerical column'}/>}
      {['heatmap', 'missing'].includes(kind) && <fieldset className="clean-options"><legend>{kind === 'missing' ? 'Columns to check (all if none selected)' : 'Columns to compare'}</legend>
        {(kind === 'missing' ? analysis.column_names : analysis.numerical).map(name => <label key={name}><input type="checkbox" checked={form.columns.includes(name)} onChange={event => change('columns',
          event.target.checked ? [...form.columns, name] : form.columns.filter(item => item !== name))}/>{name}</label>)}
      </fieldset>}
      {(kind === 'group' || (kind === 'time' && form.second)) && <Select label="How should the values be summarized?" value={form.aggregation}
        options={Object.entries(aggregate).filter(([key]) => key !== 'std')} change={value => change('aggregation', value)}/>}
      {kind === 'time' && <><Select label="Group dates by" value={form.interval} change={value => change('interval', value)}
        options={[['day','Day'],['week','Week starting Monday'],['month','Month'],['year','Year']]}/>
        <Select label="How are your dates written?" value={form.date_format} change={value => change('date_format', value)}
          options={[['iso','Year first (2026-01-31)'],['dmy','Day first (31/01/2026)'],['mdy','Month first (01/31/2026)']]}/></>}
      <details><summary>Technical Details and chart settings</summary>
        {['scatter', 'heatmap'].includes(kind) && <Select label="Relationship method" value={form.method}
          options={[['pearson','Pearson (straight-line relationship)'],['spearman','Spearman (rank relationship)']]}
          change={value => change('method', value)}/>}
        {option && <label className="data-field">{option[1]}<input type="number" min="1" max={option[2]} value={form[option[0]]}
          onChange={event => change(option[0], event.target.value)} placeholder={'Automatic, up to ' + option[2]}/></label>}
        {(kind === 'group' || (kind === 'time' && form.second)) && <button type="button" className="button" onClick={() => change('aggregation', 'std')}>Use standard deviation</button>}
        <p>Relationships use records with both values. Samples affect displayed scatter points only.</p>
      </details>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="clean-inline"><button className="button primary" type="submit">Create chart</button>
        <button className="button" type="button" onClick={() => setForm(initialChart)}>Reset settings</button></div>
    </fieldset>
  </form>
}



