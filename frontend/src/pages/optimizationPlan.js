export function searchBudget(space, strategy, requested, folds, limit) {
  const sizes = Object.values(space).map(values => values.length)
  const combinations = sizes.length ? sizes.reduce((a, b) => a * b, 1) : 0
  const trials = strategy === 'grid' ? combinations : Number(requested)
  return { combinations, trials, fits: (trials + 1) * folds + 1,
    valid: Number.isInteger(trials) && trials >= 1 && trials <= limit && trials <= combinations }
}

export function starterSpace(space) {
  return Object.fromEntries(Object.entries(space).map(([name, values], index) =>
    [name, values.slice(0, index === 0 ? 2 : 1)]))
}
