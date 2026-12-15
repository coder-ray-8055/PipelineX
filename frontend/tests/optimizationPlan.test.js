import test from 'node:test'
import assert from 'node:assert/strict'
import { searchBudget, starterSpace } from '../src/pages/optimizationPlan.js'

test('budget includes original replay and final refit without truncating grids', () => {
  assert.deepEqual(searchBudget({C:[1,10]},'grid',99,5,10),{combinations:2,trials:2,fits:16,valid:true})
  assert.equal(searchBudget({a:[1,2,3],b:[1,2,3,4]},'grid',0,5,10).valid,false)
  assert.equal(searchBudget({a:[1,2,3],b:[1,2,3,4]},'random',10,5,10).fits,56)
  assert.equal(searchBudget({a:[]},'random',2,5,10).valid,false)
  assert.deepEqual(starterSpace({a:[1,2,3],b:[1,2]}),{a:[1,2],b:[1]})
})
