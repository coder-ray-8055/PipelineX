import test from 'node:test'
import assert from 'node:assert/strict'
import { defaultMode, defaultRules, planPayload } from '../src/pages/preparationPlan.js'

test('workspace modes preserve guided, clean and custom intent', () => {
  assert.equal(defaultMode({ condition: 'raw' }, 'original'), 'raw')
  assert.equal(defaultMode({ condition: 'clean' }, 'original'), 'clean')
  assert.equal(defaultMode({ experience: 'custom' }, 'original'), 'custom')
})

test('payload requires confirmation and separates the answer and group from inputs', () => {
  const rules = defaultRules({ recommendations: ['value', 'label', 'group'].map(column => ({column, include: true})) })
  const settings = { target: 'label', group_column: 'group', confirmed: true, test_fraction: '25', seed: '42' }
  assert.throws(() => planPayload({ ...settings, confirmed: false }, rules), /confirm/i)
  assert.throws(() => planPayload(settings, rules.slice(1)), /at least one/)
  const plan = planPayload(settings, rules)
  assert.deepEqual(plan.features.map(rule => rule.column), ['value'])
  assert.equal(plan.test_fraction, .25)
  assert.equal(plan.seed, 42)
})


test('category formatting and wide-encoding permission are explicit settings', () => {
  const rules = defaultRules({ recommendations: [{ column: 'region', include: true }, { column: 'invoice_date', include: false }] })
  assert.equal(rules[0].category_case, 'none')
  assert.equal(rules[0].trim_categories, false)
  rules[0] = { ...rules[0], trim_categories: true, category_case: 'lower' }
  const plan = planPayload({ target: 'sales', group_column: '', confirmed: true, test_fraction: '25', seed: '42',
    allow_high_cardinality: true }, rules)
  assert.equal(plan.allow_high_cardinality, true)
  assert.deepEqual(plan.features.map(item => [item.column, item.trim_categories, item.category_case]), [['region', true, 'lower']])
})
