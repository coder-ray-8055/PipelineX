import test from 'node:test'
import assert from 'node:assert/strict'
import {artifactLink,connect,nextStage} from '../src/pages/pipelineGraph.js'

test('connection controls reject self and repeated edges',()=>{
  const edge=connect([],'a','b')
  assert.deepEqual(edge,[{source:'a',target:'b'}])
  assert.equal(connect(edge,'a','b'),edge)
  assert.equal(connect(edge,'a','a'),edge)
})

test('automatic dispatch avoids an evaluation awaiting explicit confirmation',()=>{
  const run={snapshot:{order:['eval','explain'],definition:{nodes:[{id:'eval',stage:'evaluate'}]}},
    states:{eval:{status:'pending'},explain:{status:'pending'}}}
  assert.equal(nextStage(run),'explain')
  assert.match(artifactLink('id','Sheet 1',{kind:'model',version_id:'v',auto_id:'a',optimization_id:'b'}),
    /evaluations\?sheet=Sheet\+1&auto=a&opt=b/)
})

import {chooseOptimization,connectionError,workflowStageSource} from '../src/pages/pipelineOptions.js'

test('connection controls distinguish incompatible ports and cycles',()=>{
  const nodes=[{id:'source',stage:'source'},{id:'clean',stage:'clean'},{id:'later',stage:'clean'},{id:'prep',stage:'prepare'}]
  const edges=[{source:'clean',target:'later'}]
  assert.match(connectionError(nodes,edges,'later','clean'),/cycle/)
  assert.match(connectionError(nodes,edges,'prep','clean'),/incompatible/)
  assert.equal(connectionError(nodes,edges,'later','prep'),'')
})

test('guided optimization preserves the typed parameter values from the server',()=>{
  assert.deepEqual(chooseOptimization({strategy:'grid'}, {id:'forest',space:{depth:[null,3,5]}}),
    {strategy:'grid',candidate:'forest',space:{depth:[null,3]}})
})

test('a new cleaning branch waits for a saved worksheet, then uses exact scoped metadata',()=>{
  const nodes=[{id:'clean',stage:'clean',config:{approved:true}},{id:'prep',stage:'prepare',config:{}}]
  const edges=[{source:'clean',target:'prep'}]
  assert.equal(workflowStageSource(nodes,edges,null,'prep','original').worksheet,null)
  const run={snapshot:{definition:{nodes:[{...nodes[0],artifact_id:null}]}},states:{
    clean:{status:'completed',artifact:{id:'derived',version_id:'derived'}},
  }}
  assert.equal(workflowStageSource(nodes,edges,run,'prep','original').worksheet,'derived')
  assert.equal(workflowStageSource(nodes,edges,{...run,states:{clean:{...run.states.clean,status:'stale'}}},'prep','original').worksheet,null)
})

test('prediction and export nodes accept an exact fitted model connection',()=>{
  const nodes=[{id:'model',stage:'model'},{id:'prepare',stage:'prepare'},
    {id:'predict',stage:'predict'},{id:'export',stage:'export'}]
  assert.equal(connectionError(nodes,[],'model','predict'),'')
  assert.equal(connectionError(nodes,[],'model','export'),'')
  assert.match(connectionError(nodes,[],'prepare','predict'),/incompatible/)
  assert.equal(artifactLink('dataset',null,{kind:'predict',version_id:'version'}),'/workspace/data/dataset/versions/version/predictions?')
})
