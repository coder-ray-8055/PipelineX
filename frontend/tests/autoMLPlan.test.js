import test from 'node:test'
import assert from 'node:assert/strict'
import { comparisonRequest, formatScore } from '../src/pages/autoMLPlan.js'

test('comparison requires saved preparation, candidates and feasible control range', () => {
  assert.equal(comparisonRequest('', null, ['dummy'], 3), null)
  assert.equal(comparisonRequest('saved', null, [], 3), null)
  assert.equal(comparisonRequest('saved', null, ['dummy'], 6), null)
  assert.deepEqual(comparisonRequest('saved', 'features', ['dummy','linear'], '3'),
    {preparation_id:'saved',feature_id:'features',candidates:['dummy','linear'],folds:3})
})

test('scores preserve positive MAE, display percentages and distinguish missing scores', () => {
  assert.equal(formatScore('mean_absolute_error', 2.15), '2.15')
  assert.equal(formatScore('balanced_accuracy', .75), '75.00%')
  assert.equal(formatScore('balanced_accuracy', null), '—')
})
