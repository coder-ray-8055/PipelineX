import test from 'node:test'
import assert from 'node:assert/strict'
import { evaluationSelection, metricValue } from '../src/pages/evaluationPlan.js'

test('evaluation requires explicit confirmation, a positive class and reuse acknowledgement', () => {
  const model = {auto_id:'baseline',optimization_id:null,previous_exposures:1,classes:[{id:'yes'},{id:'no'}]}
  assert.equal(evaluationSelection(model,'yes',false,true),null)
  assert.equal(evaluationSelection(model,'yes',true,false),null)
  assert.equal(evaluationSelection(model,'',true,true),null)
  assert.equal(evaluationSelection(model,'no',true,true).positive,'no')
  assert.equal(metricValue(null),'Unavailable')
  assert.equal(metricValue(-1.5),'-1.5')
})
