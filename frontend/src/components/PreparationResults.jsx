import { Link } from 'react-router-dom'

const fmt = value => typeof value === 'number' ? Number(value.toPrecision(6)).toString() : value === null ? 'Missing' : String(value)
const stepNames = { median: 'Middle value', mean: 'Average value', most_frequent: 'Most common value', constant: 'Fixed value',
  none: 'Unchanged', onehot: 'Separate flags', ordinal: 'Numbered categories', standard: 'Center and rescale',
  minmax: 'Set to a common range', robust: 'Scale using the middle spread' }

function PreviewTable({ subset, names }) {
  return <div className="data-table" tabIndex={0} role="region" aria-label="Scrollable prepared rows">
    <table><thead><tr><th scope="col">Source record</th>{names.map((name, i) => <th scope="col" title={name} key={i}>{name}</th>)}</tr></thead>
      <tbody>{subset.rows.map((row, i) => <tr key={subset.records[i]}><th scope="row">{subset.records[i]}</th>
        {row.map((value, j) => <td key={j}>{fmt(value)}</td>)}</tr>)}</tbody></table>
  </div>
}

function Distribution({ data }) {
  if (data.classes) return <ul>{data.classes.map(({ label, count }, i) => <li key={i}>{fmt(label)} · {count} records</li>)}</ul>
  return <p>Smallest {fmt(data.min)} · Largest {fmt(data.max)} · Average {fmt(data.mean)}</p>
}

export default function PreparationResults({ report, remove, busy }) {
  const { split, transformations } = report
  const names = report.feature_lineage.slice(0, 20).map(item => item.name)
  return <section className="data-panel">
    <h2>Your preparation preview</h2>
    <Link className="button primary" to={'/workspace/data/'+report.dataset_id+'/versions/'+report.version_id+'/features?'+new URLSearchParams({preparation:report.id,...(report.sheet?{sheet:report.sheet}:{})})}>Engineer inputs</Link>
    {' '}<Link className="button" to={'/workspace/data/'+report.dataset_id+'/versions/'+report.version_id+'/automl?'+new URLSearchParams({preparation:report.id,...(report.sheet?{sheet:report.sheet}:{})})}>Build a model</Link>
    <p>{report.filename}{report.sheet ? ' · ' + report.sheet : ''}. Preparing {report.spec.target} as a {report.spec.task === 'classification' ? 'category' : 'number'}.</p>
    <dl className="data-facts"><div><dt>Training records</dt><dd>{split.train_rows}</dd></div><div><dt>Held-out records</dt><dd>{split.test_rows}</dd></div>
      <div><dt>Prepared inputs</dt><dd>{report.feature_count}</dd></div><div><dt>Actual test share</dt><dd>{(split.actual_test_fraction * 100).toFixed(1)}%</dd></div></dl>
    {split.excluded_missing_target > 0 && <p>{split.excluded_missing_target} records without an answer were excluded by your setting.</p>}
    <p>Missing-value rules, category choices, and numerical scales were learned from training records. The held-out records used those same rules.</p>
    <h3>Answer distribution</h3><div className="prep-distribution"><div><strong>Training set</strong><Distribution data={split.train_distribution}/></div>
      <div><strong>Held-out set</strong><Distribution data={split.test_distribution}/></div></div>
    <h3>Changes made to inputs</h3><ul className="data-list">{transformations.map(item => <li key={item.column}>
      <strong>{item.column}</strong><p>{item.kind === 'numeric' ? 'Numbers' : 'Categories'} · Fill: {stepNames[item.imputation]} ·
        {item.encoding ? ' Format: ' + stepNames[item.encoding] : ' Scale: ' + stepNames[item.scaling]} · {item.output_count} prepared inputs</p>
      {item.fill_display != null && <p>Training fill: {item.fill_display}</p>}
      {item.training_categories != null && <p>{item.training_categories} different training categories.</p>}
      {item.unseen_test > 0 && <p>{item.unseen_test} held-out entries use a category absent from training.</p>}
    </li>)}</ul>
    <h3>Things to review</h3><ul className="data-list">{report.warnings.map(item => <li key={item}>{item}</li>)}</ul>
    <h3>Prepared data</h3><p>Showing up to eight records and twenty inputs in each set. Numbers at the left identify source records in this worksheet version.</p>
    <details><summary>Show training rows</summary><PreviewTable subset={split.train_preview} names={names}/></details>
    <details open><summary>Show held-out rows</summary><PreviewTable subset={split.test_preview} names={names}/></details>
    <details><summary>Technical Details</summary><p>Split: {split.method}. Related groups: {split.groups}. Seed: {report.spec.seed}.</p>
      <pre>{JSON.stringify({ target_extremes: report.target_extremes, transformations: transformations.map(({ learned_fill, fill_display, ...item }) => ({ ...item, learned_fill: fill_display ?? learned_fill })), feature_lineage: report.feature_lineage }, null, 2)}</pre></details>
    <button type="button" className="button" disabled={busy} onClick={remove}>Remove saved preview</button>
  </section>
}
