export const chartKinds = {
  histogram: 'How numerical values are spread', box: 'Find unusually high or low values',
  bar: 'How often values appear', scatter: 'Compare two numerical columns',
  heatmap: 'How information is related', group: 'Compare information across groups',
  time: 'How information changes over time', missing: 'Where information is missing',
}
export const aggregate = {
  count: 'Count records', mean: 'Average value', median: 'Middle value', sum: 'Total',
  min: 'Smallest value', max: 'Largest value', std: 'Standard deviation',
}
export const restricted = 'To keep your future prediction results fair, this comparison will be available after your data is separated for training and testing.'
export const initialChart = { kind: 'histogram', first: '', second: '', columns: [], method: 'pearson',
  aggregation: 'mean', interval: 'month', date_format: 'iso', bins: '', top_n: '' }

export function versionFor(versions, requested) {
  if (requested === 'original') return versions.versions.find(item => item.parent === null)?.id
  if (requested) return versions.versions.find(item => item.id === requested)?.id
  return versions.active
}

export function transition(state, event) {
  if (event.type === 'loading') return { status: 'loading', version: event.version, data: null, error: '' }
  if (event.version !== state.version) return state
  if (event.type === 'loaded') return { ...state, status: 'ready', data: event.data, error: '' }
  return { ...state, status: 'error', data: null, error: event.error }
}

export function formPayload(form, analysis) {
  const { kind, first, second } = form
  let columns = form.columns
  if (!['heatmap', 'missing'].includes(kind)) columns = [first, second].filter(Boolean)
  if (!['heatmap', 'missing'].includes(kind) && !first) throw Error('Choose the first column.')
  if (['scatter', 'group'].includes(kind) && !second) throw Error('Choose the second column.')
  if (kind === 'heatmap' && columns.length < 2) throw Error('Choose at least two columns.')
  if (new Set(columns).size !== columns.length) throw Error('Choose different columns to compare.')
  if (['scatter','heatmap','group','time'].includes(kind) && columns.length > 1 &&
      columns.some(name => analysis.protected_columns.includes(name))) throw Error(restricted)
  if (kind === 'heatmap' && columns.length > analysis.limits.heatmap) throw Error('Choose fewer columns for this chart.')
  const cfg = { kind, columns }
  if (['scatter', 'heatmap'].includes(kind)) cfg.method = form.method
  if (['group', 'time'].includes(kind)) cfg.aggregation = kind === 'time' && !second ? 'count' : form.aggregation
  if (kind === 'time') Object.assign(cfg, { interval: form.interval, date_format: form.date_format })
  const parameter = kind === 'histogram' ? ['bins', analysis.limits.bins]
    : kind === 'bar' ? ['top_n', analysis.limits.categories] : kind === 'group' ? ['top_n', analysis.limits.groups] : null
  if (parameter && form[parameter[0]] !== '') {
    const value = Number(form[parameter[0]])
    if (!Number.isInteger(value) || value < 1 || value > parameter[1]) throw Error('Enter a whole number within the shown limits.')
    cfg[parameter[0]] = value
  }
  return cfg
}

export function selectedChart(charts, id) {
  return charts.find(chart => chart.id === id) || charts[0] || null
}

export function hasValues(chart) {
  return chart.data.some(row => chart.config.kind === 'scatter' ? Number.isFinite(row.x) && Number.isFinite(row.y)
    : chart.config.kind === 'box' ? Number.isFinite(row.median) : Number.isFinite(row.value))
}

export function evidenceLines(insight, format) {
  return Object.entries(insight.evidence).map(([name, value]) => [name, format(value)])
}

