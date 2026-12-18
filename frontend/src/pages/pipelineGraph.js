export const labels = {
  source:'Worksheet', profile:'Understand your data', clean:'Improve your data',
  explore:'Explore your data', prepare:'Prepare for predictions', engineer:'Build more useful inputs',
  compare:'Compare models', optimize:'Improve a model', model:'Choose a fitted model',
  evaluate:'Check held-out performance', explain:'Understand the model', predict:'Make predictions', export:'Download trained model',
}

export const defaults = {
  prepare:{task:'regression',target:'',confirmed:false,features:[]},
  engineer:{approved:false,transformations:[]},
  compare:{candidates:['dummy','linear','forest'],folds:3},
  optimize:{candidate:'linear',strategy:'grid',space:{alpha:[0.1,1]}},
  explain:{scope:'global',selected_class:null},
}

export function connect(edges, source, target) {
  if (!source || source === target || edges.some(edge => edge.source === source && edge.target === target)) return edges
  return [...edges,{source,target}]
}

export function nextStage(run) {
  const waitingForEvaluation = new Set(run.snapshot.definition.nodes.filter(node=>
    node.stage==='evaluate' && !node.artifact_id && !node.skip).map(node=>node.id))
  return run.snapshot.order.find(id => run.states[id]?.status === 'pending' && !waitingForEvaluation.has(id))
}

export function artifactLink(dataset, sheet, artifact) {
  const root = '/workspace/data/'+dataset
  const query = new URLSearchParams(sheet ? {sheet} : {})
  const version = artifact.version_id
  const scope = root+'/versions/'+version
  if (artifact.kind==='worksheet') return root+'/explore?'+new URLSearchParams({...Object.fromEntries(query),version})
  if (artifact.kind==='profile' || artifact.kind==='explore') return root+'/explore?'+new URLSearchParams({...Object.fromEntries(query),version})
  if (artifact.kind==='prepare') return root+'/prepare?'+new URLSearchParams({...Object.fromEntries(query),version})
  if (artifact.kind==='engineer') return scope+'/features?'+new URLSearchParams({...Object.fromEntries(query),preparation:artifact.preparation_id})
  if (artifact.kind==='compare') return scope+'/automl?'+new URLSearchParams({...Object.fromEntries(query),run:artifact.id})
  if (artifact.kind==='optimize') return scope+'/automl/'+artifact.auto_id+'/optimization?'+query
  if (artifact.kind==='model') {
    query.set('auto',artifact.auto_id)
    if (artifact.optimization_id) query.set('opt',artifact.optimization_id)
    return scope+'/evaluations?'+query
  }
  if (artifact.kind==='predict' || artifact.kind==='export') {
    if (artifact.auto_id) query.set('auto',artifact.auto_id)
    if (artifact.optimization_id) query.set('opt',artifact.optimization_id)
    if (artifact.id) query.set('result',artifact.id)
    return scope+'/'+(artifact.kind==='predict' ? 'predictions' : 'exports')+'?'+query
  }
  return scope+'/'+(artifact.kind==='evaluate' ? 'evaluations' : 'explanations')+'?'+query
}
