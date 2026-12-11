export function defaultMode(preferences, requested) {
  if (preferences.experience === 'custom') return 'custom'
  return requested && requested !== 'original' || preferences.condition === 'clean' ? 'clean' : 'raw'
}

export function defaultRules(guidance) {
  return guidance.recommendations.map(item => ({
    column: item.column, included: item.include, kind: 'auto', imputation: 'auto',
    encoding: 'onehot', scaling: 'none', constant: '', trim_categories: false, category_case: 'none',
  }))
}

export function planPayload(settings, rules) {
  if (!settings.target || !settings.confirmed) throw Error('Choose an answer column and confirm the prediction type.')
  const features = rules.filter(rule => rule.included && rule.column !== settings.target && rule.column !== settings.group_column)
    .map(({ included, constant, ...rule }) => ({ ...rule, constant: rule.imputation === 'constant' && constant !== '' ? constant : null }))
  if (!features.length) throw Error('Choose at least one input column.')
  return { ...settings, group_column: settings.group_column || null,
    test_fraction: Number(settings.test_fraction) / 100, seed: Number(settings.seed), features }
}


