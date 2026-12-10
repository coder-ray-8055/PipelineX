import { useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Scatter,
  ScatterChart, Tooltip, XAxis, YAxis,
} from 'recharts'
import { hasValues } from '../pages/explorationState'

const number = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 6 })
export function formatValue(value) {
  if (value === null || value === undefined) return 'Unavailable'
  if (typeof value === 'number') return Math.abs(value) >= 1e7 || (value !== 0 && Math.abs(value) < 1e-4) ? value.toExponential(3) : number.format(value)
  return typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value)
}
const short = value => String(value).length > 13 ? String(value).slice(0, 12) + '…' : String(value)
const color = '#a6a8ff'

function Plot({ chart }) {
  const { config, data, x_label, y_label } = chart
  const axis = { tick: { fill: '#a5a8b4', fontSize: 11 }, tickLine: false, axisLine: { stroke: '#343744' } }
  const tooltip = <Tooltip contentStyle={{ background: '#17191f', border: '1px solid #454862', color: '#f4f5f8' }}
    itemStyle={{ color: '#e0e1ff' }} formatter={value => formatValue(value)} />
  const grid = <CartesianGrid stroke="#252830" strokeDasharray="3 4" />
  if (config.kind === 'heatmap') {
    const labels = config.columns
    const cells = new Map(data.map(row => [JSON.stringify([row.x, row.y]), row]))
    return <div className="eda-heat" tabIndex={0} role="region" aria-label="Scrollable relationship grid">
      <div className="eda-heat-grid" style={{ gridTemplateColumns: '100px repeat(' + labels.length + ', minmax(76px, 1fr))' }}>
        <span/>{labels.map(label => <strong key={label} title={label}>{short(label)}</strong>)}
        {labels.flatMap(y => [<strong key={'row-' + y} title={y}>{short(y)}</strong>, ...labels.map(x => {
          const cell = cells.get(JSON.stringify([x,y]))
          const value = cell?.value
          const fill = value == null ? '#252830' : value >= 0 ? 'rgba(99,102,241,' + (.2 + Math.abs(value)*.55) + ')' : 'rgba(231,116,109,' + (.15 + Math.abs(value)*.42) + ')'
          return <span key={JSON.stringify([x,y])} style={{ background: fill }} title={x + ' / ' + y + ' · ' + cell?.n + ' complete pairs'}>
            {value == null ? '—' : value.toFixed(2)}<small>{cell?.n} pairs</small>
          </span>
        })])}
      </div>
    </div>
  }
  if (config.kind === 'box') {
    const box = data[0]
    const scale = Math.max(Math.abs(box.min), Math.abs(box.max), 1e-300)
    const low = box.min / scale
    const span = box.max / scale - low
    const at = value => span ? 45 + 510 * (value / scale - low) / span : 300
    return <svg className="eda-box" viewBox="0 0 600 130" role="img" aria-label={'Middle value ' + formatValue(box.median)}>
      <title>{chart.title}</title>
      <line x1={at(box.min)} x2={at(box.max)} y1="52" y2="52" stroke={color}/>
      <rect x={at(box.q1)} y="30" width={Math.max(2, at(box.q3)-at(box.q1))} height="44" fill="#303164" stroke={color}/>
      {[box.min, box.median, box.max].map((val, i) => <line key={i} x1={at(val)} x2={at(val)} y1="32" y2="72" stroke={color} strokeWidth="2"/>)}
      <text x="45" y="99" textAnchor="start" fill="#a5a8b4">{formatValue(box.min)}</text>
      <text x="555" y="99" textAnchor="end" fill="#a5a8b4">{formatValue(box.max)}</text>
      <text x="300" y="121" textAnchor="middle" fill="#f4f5f8">Middle: {formatValue(box.median)}</text>
    </svg>
  }
  return <div className="eda-plot">
    <ResponsiveContainer width="100%" height={315} minWidth={0} initialDimension={{width: 450, height: 315}}>
      {config.kind === 'scatter' ? <ScatterChart margin={{ top: 14, right: 20, left: 5, bottom: 18 }}>
        {grid}<XAxis {...axis} dataKey="x" type="number" name={x_label} domain={['dataMin', 'dataMax']} tickFormatter={formatValue}/>
        <YAxis {...axis} dataKey="y" type="number" name={y_label} domain={['dataMin', 'dataMax']} tickFormatter={formatValue} width={69}/>
        {tooltip}<Scatter data={data} fill={color} isAnimationActive={false}/>
      </ScatterChart> : config.kind === 'time' ? <LineChart data={data} margin={{ top: 14, right: 20, left: 5, bottom: 18 }}>
        {grid}<XAxis {...axis} dataKey="label" tickFormatter={short} minTickGap={24}/><YAxis {...axis} tickFormatter={formatValue} width={69}/>
        {tooltip}<Line type="linear" dataKey="value" name={y_label} stroke={color} strokeWidth={2} isAnimationActive={false} connectNulls={false}/>
      </LineChart> : <BarChart data={data} margin={{ top: 14, right: 20, left: 5, bottom: 18 }}
        barCategoryGap={config.kind === 'histogram' ? 1 : '16%'}>
        {grid}<XAxis {...axis} dataKey="label" tickFormatter={short} minTickGap={22}/><YAxis {...axis} tickFormatter={formatValue} width={69}/>
        {tooltip}<Bar dataKey="value" name={y_label} fill={color} isAnimationActive={false} />
      </BarChart>}
    </ResponsiveContainer>
  </div>
}

const rowLabels = { label: 'Value or group', x: 'First column', y: 'Second column', n: 'Values used', records: 'Records',
  value: 'Result', percent: 'Share (%)', rare: 'Rare category', aggregate: 'Combined categories', min: 'Lower end',
  max: 'Upper end', median: 'Middle value', q1: 'Lower quarter', q3: 'Upper quarter', lower: 'From', upper: 'To' }

export default function ExplorationChart({ chart, download }) {
  const [page, setPage] = useState(0)
  const fields = Object.keys(chart.data[0] || {})
  const visible = chart.data.slice(page * 20, page * 20 + 20)
  const available = hasValues(chart)
  return <section className="data-panel eda-chart" id="exploration-chart" tabIndex={-1}>
    <h2>{chart.title}</h2>
    <p>{chart.observations.toLocaleString()} observations used{chart.omitted ? ' · ' + chart.omitted.toLocaleString() + ' omitted' : ''}.
      {chart.sampled ? ' The chart displays ' + chart.data.length + ' sampled points.' : ''}</p>
    <p>{chart.x_label} · {chart.y_label}</p>
    {chart.limitations.map(note => <p key={note}>{note}</p>)}
    {available ? <Plot chart={chart}/> : <p role="status">There are no measured values to draw for these settings. Try another column or format.</p>}
    {chart.config.kind === 'heatmap' && <p>Cells include the measured value and complete-pair count. A dash means the measure is unavailable.</p>}
    {available && <div className="clean-inline"><a className="button" href={download(chart.id, 'png')}>Download PNG</a>
      <a className="button" href={download(chart.id, 'svg')}>Download SVG</a></div>}
    {fields.length > 0 && <details><summary>View chart values as a table</summary>
      <div className="data-table" tabIndex={0} role="region" aria-label="Chart values">
        <table><thead><tr>{fields.map(field => <th scope="col" key={field}>{rowLabels[field] || field}</th>)}</tr></thead>
          <tbody>{visible.map((row, index) => <tr key={index}>{fields.map(field => <td key={field}>{formatValue(row[field])}</td>)}</tr>)}</tbody></table>
      </div>
      {chart.data.length > 20 && <div className="workspace-actions">
        <button className="button" disabled={!page} onClick={() => setPage(page - 1)}>Previous values</button>
        <span aria-live="polite">{page * 20 + 1}–{page * 20 + visible.length} of {chart.data.length}</span>
        <button className="button" disabled={(page + 1) * 20 >= chart.data.length} onClick={() => setPage(page + 1)}>Next values</button>
      </div>}
    </details>}
    <details><summary>Technical Details</summary><dl className="data-facts">
      {Object.entries({ chart: chart.config.kind, ...chart.details }).map(([name, value]) => <div key={name}><dt>{name.replaceAll('_', ' ')}</dt><dd>{formatValue(value)}</dd></div>)}
    </dl></details>
  </section>
}

