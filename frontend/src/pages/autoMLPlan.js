export const models = [
  ['dummy', 'Simple reference'],
  ['linear', 'Linear model'],
  ['forest', 'Random forest'],
]

export function comparisonRequest(preparation, feature, candidates, folds) {
  if (!preparation || !candidates.length) return null
  const count = Number(folds)
  if (!Number.isInteger(count) || count < 2 || count > 5) return null
  return { preparation_id: preparation, feature_id: feature || null, candidates, folds: count }
}

export function formatScore(metric, score) {
  if (score === null || score === undefined) return '—'
  return metric === 'balanced_accuracy' ? (100 * score).toFixed(2) + '%' : Number(score.toPrecision(5)).toString()
}
