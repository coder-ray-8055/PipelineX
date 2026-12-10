export const methods = {
  fill_constant: 'Use a value you choose', fill_mean: 'Use the average value',
  fill_median: 'Use the middle value', fill_mode: 'Use the most common value',
  drop_incomplete: 'Remove incomplete records', duplicate_first: 'Keep the first repeated record',
  duplicate_last: 'Keep the last repeated record', duplicate_selected: 'Remove selected repeated records',
  trim: 'Remove spaces at the start and end', collapse_spaces: 'Reduce repeated spaces inside text',
  lower: 'Use lowercase', upper: 'Use uppercase', title: 'Capitalize each word',
  replace_categories: 'Replace or merge selected labels', to_number: 'Read text as numbers',
  to_text: 'Write numbers as text', to_boolean: 'Match selected values to true or false',
  parse_date: 'Read values as dates', format_date: 'Use one date format',
  replace_unusual: 'Replace selected unusual values', drop_unusual: 'Remove selected unusual records',
  fixed_limits: 'Apply limits you choose', clip_iqr: 'Limit values using the middle spread',
  rename: 'Rename a column', drop_columns: 'Remove columns', reorder: 'Reorder columns',
}
export const learned = new Set(['fill_mean', 'fill_median', 'fill_mode', 'clip_iqr'])
export const rowsMethods = new Set(['duplicate_selected', 'replace_unusual', 'drop_unusual'])
export const valueMethods = new Set(['fill_constant', 'replace_unusual'])
export const multiMethods = new Set(['drop_columns', 'drop_incomplete', 'duplicate_first', 'duplicate_last', 'duplicate_selected'])
export const dateFormats = {
  '%Y-%m-%d': 'Year-month-day (2026-01-31)', '%d/%m/%Y': 'Day/month/year (31/01/2026)',
  '%m/%d/%Y': 'Month/day/year (01/31/2026)', '%Y/%m/%d': 'Year/month/day (2026/01/31)',
  '%d-%m-%Y': 'Day-month-year (31-01-2026)', '%m-%d-%Y': 'Month-day-year (01-31-2026)',
}

const blankValue = () => ({ type: 'text', text: '' })
export function operation(id, method, columns = []) {
  return { id, method, columns, rows: '', value: blankValue(), name: '', input_format: '',
    output_format: '', minimum: '', maximum: '', replacements: [{ source: blankValue(), value: blankValue() }] }
}

export function editPlan(state, operations) {
  return { ...state, operations, preview: null, approved: false, confirm_removal: false, confirm_target: false, error: '' }
}

export function withPreview(state, preview) {
  return { ...state, preview, approved: false, confirm_removal: false, confirm_target: false, error: '' }
}

export function canApply(state) {
  return Boolean(state.preview && state.approved &&
    (!state.preview.requires_removal || state.confirm_removal) &&
    (!state.preview.requires_target || state.confirm_target))
}

export function errorState(state, error) {
  return { ...(error.status === 409 ? editPlan(state, state.operations) : state), error: error.message }
}

export function comparisonRows({ before, after }) {
  return [
    ['Records', before.rows, after.rows], ['Columns', before.columns, after.columns],
    ['Missing entries', before.missing, after.missing], ['Repeated records', before.repeated, after.repeated],
    ['Findings', before.issues, after.issues], ['Quality estimate', before.quality, after.quality],
    ['Information present (%)', before.dimensions.completeness, after.dimensions.completeness],
    ['Distinct records (%)', before.dimensions.uniqueness, after.dimensions.uniqueness],
  ]
}

export function restoreBody(sheet, source, confirmed) {
  if (!confirmed) return null
  return { sheet, source_version: source }
}

function numeric(value) {
  if (!value.trim() || !Number.isFinite(Number(value))) throw new Error('Enter a valid number.')
  return Number(value)
}

function scalar({ type, text }) {
  if (type === 'number') return numeric(text)
  if (type === 'true') return true
  if (type === 'false') return false
  return text
}

export function operationPayload(entry) {
  const { method, columns } = entry
  const result = { method, columns }
  if (!method.startsWith('duplicate_') && !columns.length) throw new Error('Choose a column for each improvement.')
  if (rowsMethods.has(method)) {
    const tokens = entry.rows.split(/[\s,]+/).filter(Boolean)
    if (!tokens.length || tokens.some(token => !/^\d+$/.test(token) || Number(token) < 1)) throw new Error('Enter valid record numbers.')
    result.rows = tokens.map(Number)
  }
  if (valueMethods.has(method)) {
    result.value = scalar(entry.value)
    if (result.value === '') throw new Error('Enter a replacement value.')
  }
  if (method === 'rename') {
    if (!entry.name.trim()) throw new Error('Enter the new column name.')
    result.name = entry.name.trim()
  }
  if (method === 'parse_date' || method === 'format_date') {
    if (!entry.input_format || (method === 'format_date' && !entry.output_format)) throw new Error('Choose an explicit date format.')
    result.input_format = entry.input_format
    if (method === 'format_date') result.output_format = entry.output_format
  }
  if (method === 'fixed_limits') {
    result.minimum = numeric(entry.minimum)
    result.maximum = numeric(entry.maximum)
  }
  if (method === 'replace_categories' || method === 'to_boolean') {
    result.replacements = entry.replacements.map(pair => ({
      source: scalar(pair.source), value: method === 'to_boolean' ? pair.value.type === 'true' : scalar(pair.value),
    }))
  }
  return result
}

