export function evaluationSelection(model, positive, confirmed, reuse) {
  if (!model || !confirmed || (model.previous_exposures > 0 && !reuse)) return null
  if (model.classes.length === 2 && !model.classes.some(item => item.id === positive)) return null
  return {auto_id:model.auto_id,optimization_id:model.optimization_id,
    positive:model.classes.length === 2 ? positive : null,confirmed,acknowledge_reuse:reuse}
}

export function metricValue(value, percentage = false) {
  if (value === null || value === undefined) return 'Unavailable'
  return percentage ? (value*100).toFixed(2)+'%' : Number(value.toPrecision(5)).toString()
}
