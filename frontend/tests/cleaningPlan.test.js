import test from 'node:test'
import assert from 'node:assert/strict'
import { operation, operationPayload, withPreview, canApply, editPlan, errorState, comparisonRows, restoreBody } from '../src/pages/cleaningPlan.js'

test('recommendation drafts only submit the selected method and applicable settings', () => {
  const entry = operation(1, 'fill_constant', ['quantity'])
  entry.value = { type: 'number', text: '0' }
  assert.deepEqual(operationPayload(entry), { method: 'fill_constant', columns: ['quantity'], value: 0 })
  assert.deepEqual(operationPayload({ ...entry, method: 'fill_median' }), { method: 'fill_median', columns: ['quantity'] })
  assert.throws(() => operationPayload({ ...entry, value: { type: 'number', text: '' } }), /valid number/)
  assert.throws(() => operationPayload({ ...entry, method: 'format_date' }), /date format/)
})

test('preview and special approval are required, and edits clear approval', () => {
  let state = withPreview(editPlan({}, ['selected']), { requires_removal: true, requires_target: true })
  assert.equal(canApply(state), false)
  state = { ...state, approved: true, confirm_removal: true }
  assert.equal(canApply(state), false)
  state.confirm_target = true
  assert.equal(canApply(state), true)
  assert.equal(canApply(editPlan(state, [])), false)
  assert.equal(errorState(state, { status: 409, message: 'New version' }).preview, null)
  assert.equal(errorState(state, { status: 422, message: 'Choose an option' }).error, 'Choose an option')
})

test('comparison rows display supplied numbers and restore only after confirmation', () => {
  const before = { rows: 12, columns: 8, missing: 2, repeated: 1, quality: 95.42, issues: 8,
    dimensions: { completeness: 97.92, uniqueness: 91.67 } }
  const after = { ...before, rows: 11, repeated: 0, quality: 99.32 }
  const rows = comparisonRows({ before, after })
  assert.deepEqual(rows[0], ['Records', 12, 11])
  assert.deepEqual(rows[5], ['Quality estimate', 95.42, 99.32])
  assert.equal(restoreBody('Sales', 'v1', false), null)
  assert.deepEqual(restoreBody('Sales', 'v1', true), { sheet: 'Sales', source_version: 'v1' })
})

