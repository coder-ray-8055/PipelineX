import test from 'node:test'
import assert from 'node:assert/strict'
import { evidenceLines, formPayload, hasValues, initialChart, selectedChart, transition, versionFor } from '../src/pages/explorationState.js'

test('version switching clears old data and ignores old completions', () => {
  const ready = transition({ version: 'old' }, { type: 'loaded', version: 'old', data: { rows: 12 } })
  const waiting = transition(ready, { type: 'loading', version: 'next' })
  assert.equal(waiting.data, null)
  assert.equal(transition(waiting, { type: 'loaded', version: 'old' }), waiting)
  assert.equal(transition(waiting, { type: 'failed', version: 'next', error: 'missing' }).error, 'missing')
  assert.equal(versionFor({ active: 'b', versions: [{ id: 'a', parent: null }] }, 'original'), 'a')
})

test('custom chart validates required choices, limits and protected targets', () => {
  const data = { protected_columns: ['target'], limits: { bins: 20, heatmap: 5 } }
  assert.throws(() => formPayload(initialChart, data), /first column/)
  assert.throws(() => formPayload({ ...initialChart, first: 'n', bins: '21' }, data), /within/)
  assert.throws(() => formPayload({ ...initialChart, kind: 'scatter', first: 'target', second: 'n' }, data), /training and testing/)
  assert.deepEqual(formPayload({ ...initialChart, first: 'target' }, data), { kind: 'histogram', columns: ['target'] })
})

test('chart picker, missing values and evidence presentation use server data', () => {
  const chart = { id: 'b', config: { kind: 'bar' }, data: [{ value: 0 }] }
  assert.equal(selectedChart([chart], 'missing'), chart)
  assert.equal(selectedChart([], 'missing'), null)
  assert.equal(hasValues(chart), true)
  assert.equal(hasValues({ ...chart, data: [{ value: null }] }), false)
  assert.deepEqual(evidenceLines({ evidence: { Records: 0, Average: null } }, x => x ?? 'Unavailable'),
    [['Records', 0], ['Average', 'Unavailable']])
})

