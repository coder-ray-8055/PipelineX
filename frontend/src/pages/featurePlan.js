export const parts = { year: 'Year', month: 'Month', day: 'Day', weekday: 'Day of the week',
  quarter: 'Quarter', weekend: 'Weekend flag' }
export const methodNames = { date: 'Extract date parts', log: 'Compress large numbers', bin: 'Group numbers into ranges',
  add: 'Add', subtract: 'Subtract', multiply: 'Multiply', divide: 'Divide' }
export const interaction = method => ['add', 'subtract', 'multiply', 'divide'].includes(method)

export function step(method = 'date', column = '', other = '') {
  return { method, column, other, components: method === 'date' ? ['year','month'] : [], date_format: 'iso', bins: '5', strategy: 'quantile' }
}

export function requestBody(state, preparationId) {
  if (!state.approved) throw Error('Review and approve the settings before running a preview.')
  return {
    preparation_id: preparationId, approved: true, allow_risky: state.allowRisky, excluded: state.excluded,
    transformations: state.steps.map(item => {
      if (!item.column || (interaction(item.method) && (!item.other || item.other === item.column))) {
        throw Error('Choose existing and distinct source columns for each interaction.')
      }
      if (item.method === 'date' && !item.components.length) throw Error('Choose at least one date part.')
      const data = { method: item.method, column: item.column }
      if (interaction(item.method)) data.other = item.other
      if (item.method === 'date') Object.assign(data, { components: item.components, date_format: item.date_format })
      if (item.method === 'bin') Object.assign(data, { bins: Number(item.bins), strategy: item.strategy })
      return data
    }),
    selection: {
      variance: state.variance === '' ? null : Number(state.variance),
      correlation: state.correlation === '' ? null : Number(state.correlation),
      method: state.method,
      count: state.method === 'none' ? null : Number(state.count),
    },
    pca: state.pca === 'none' ? null : state.pca === 'count' ? { components: Number(state.components) } : { variance: Number(state.share) / 100 },
  }
}

export function edit(state, next) {
  return { ...state, ...next, approved: false }
}

