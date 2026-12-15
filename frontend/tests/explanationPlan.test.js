import test from 'node:test'
import assert from 'node:assert/strict'
import { explanationLink, explanationRequest } from '../src/pages/explanationPlan.js'

test('training explanation request carries model scope, selected class and original record',()=>{
  const model={auto_id:'base',optimization_id:'optimized',classes:[{id:'yes'}]}
  assert.equal(explanationRequest(model,'global','',3),null)
  assert.equal(explanationRequest(model,'local','yes',''),null)
  assert.deepEqual(explanationRequest(model,'local','yes','12'),{
    auto_id:'base',optimization_id:'optimized',scope:'local',selected_class:'yes',record:12})
  assert.match(explanationLink('data','version','Sheet 2','base','optimized'),/auto=base&opt=optimized&sheet=Sheet\+2/)
})
