import test from 'node:test'
import assert from 'node:assert/strict'
import { edit, requestBody, step } from '../src/pages/featurePlan.js'

const state = { steps: [], excluded: [], variance: '', correlation: '', method: 'none', count: '2',
  pca: 'none', approved: true, allowRisky: false }

test('editing invalidates approval and interactions keep both distinct sources', () => {
  assert.throws(()=>requestBody(edit(state,{steps:[step('log','x')]}),'id'),/approve/)
  assert.throws(()=>requestBody({...state,steps:[step('divide','x','x')]},'id'),/distinct/)
  const answer = requestBody({...state,steps:[step('divide','x','y')]},'id')
  assert.deepEqual(answer.transformations,[{method:'divide',column:'x',other:'y'}])
})

test('date extraction and optional PCA are serialized explicitly', () => {
  const answer = requestBody({...state,steps:[step('date','start')],pca:'share',share:'90'},'id')
  assert.deepEqual(answer.pca,{variance:.9})
  assert.deepEqual(answer.transformations[0].components,['year','month'])
  assert.equal(answer.selection.count,null)
})

