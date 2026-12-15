export function explanationRequest(model, scope, selectedClass, record) {
  if (!model || !['local','global'].includes(scope)) return null
  if (model.classes.length && !model.classes.some(item=>item.id===selectedClass)) return null
  const number = Number(record)
  if (scope==='local' && (!Number.isSafeInteger(number) || number<1)) return null
  return {auto_id:model.auto_id,optimization_id:model.optimization_id,scope,
    selected_class:model.classes.length ? selectedClass : null,record:scope==='local' ? number : null}
}

export function explanationLink(datasetId,versionId,sheet,autoId,optimizationId) {
  return '/workspace/data/'+datasetId+'/versions/'+versionId+'/explanations?'+new URLSearchParams(
    {auto:autoId,...(optimizationId ? {opt:optimizationId} : {}),...(sheet ? {sheet} : {})})
}
