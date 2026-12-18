export function workflowStageSource(nodes, edges, run, id, version) {
  const visited = new Set()
  let worksheet = version
  const artifacts = {}
  function visit(key) {
    if (visited.has(key)) return
    visited.add(key)
    for (const edge of edges.filter(edge=>edge.target===key)) visit(edge.source)
    const node = nodes.find(item=>item.id===key)
    if (!node || node.skip) return
    const previous = run?.snapshot.definition.nodes.find(item=>item.id===key)
    const state = run?.states[key]
    const same = previous && previous.artifact_id===(node.artifact_id ?? null) &&
      JSON.stringify(previous.config)===JSON.stringify(node.config)
    const artifact = same && state?.status==='completed' ? state.artifact : null
    if (key!==id && node.stage==='clean') worksheet=node.artifact_id || artifact?.id || null
    if (key!==id && artifact && artifact.version_id===worksheet) artifacts[node.stage]=artifact
  }
  visit(id)
  return {worksheet, artifacts}
}

export function chooseOptimization(config, option) {
  const [parameter, values] = Object.entries(option.space)[0]
  return {...config,candidate:option.id,space:{[parameter]:values.slice(0,2)}}
}

export function connectionError(nodes, edges, source, target) {
  const from = nodes.find(node=>node.id===source)
  const to = nodes.find(node=>node.id===target)
  if (!from || !to || source===target) return 'Choose two different stages.'
  const todo=[target]
  const seen=new Set()
  while (todo.length) {
    const key=todo.pop()
    if (key===source) return 'This connection would create a cycle.'
    if (seen.has(key)) continue
    seen.add(key)
    todo.push(...edges.filter(edge=>edge.source===key).map(edge=>edge.target))
  }
  const kinds = {profile:['source','clean'],clean:['source','clean'],explore:['source','clean'],
    prepare:['source','clean'],engineer:['prepare'],compare:['prepare','engineer'],optimize:['compare'],
    model:['compare','optimize'],evaluate:['model'],explain:['model'],predict:['model'],export:['model']}
  if (!kinds[to.stage]?.includes(from.stage)) return 'These stages have incompatible inputs.'
  const parent = edges.filter(edge=>edge.target===target).map(edge=>nodes.find(node=>node.id===edge.source)?.stage)
  if (parent.includes(from.stage) || (parent.length && to.stage!=='compare')) return 'Disconnect the current input first.'
  return ''
}
