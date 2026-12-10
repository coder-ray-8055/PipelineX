import test from 'node:test'
import assert from 'node:assert/strict'
import { steps, readPreferences, choiceLabel, storageKey } from '../src/pages/workspaceChoices.js'

test('each step accepts only defined choices', () => {
  for (const step of steps) {
    for (const [id, label] of step.options) assert.equal(choiceLabel(step, id), label)
    assert.equal(choiceLabel(step, 'invalid'), undefined)
  }
})

test('saved choices are filtered and invalid storage can be recovered', () => {
  assert.deepEqual(readPreferences({ getItem: key => {
    assert.equal(key, storageKey)
    return '{"goal":"number","condition":"invalid","experience":"custom","extra":"ignored"}'
  } }), { goal: 'number', experience: 'custom' })
  assert.deepEqual(readPreferences({ getItem: () => '{' }), {})
  assert.deepEqual(readPreferences({ getItem: () => { throw new Error('storage denied') } }), {})
})
