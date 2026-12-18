import {useEffect, useState} from 'react'
import {Background, Controls, Handle, Position, ReactFlow, useNodesState} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import NativePipelineCanvas from './PipelineCanvas'
import {labels} from '../pages/pipelineGraph'

function StageNode({data}) {
  return <div className="pipeline-flow-node">
    {data.stage !== 'source' && <Handle type="target" position={Position.Left}/>}
    <strong>{labels[data.stage]}</strong><span>{data.status}</span>
    <Handle type="source" position={Position.Right}/>
  </div>
}

const nodeTypes = {stage: StageNode}

export default function WorkflowCanvas(props) {
  const {nodes,edges,selected,status,onSelect,onMove,onConnect} = props
  const [useNative,setUseNative] = useState(false)
  const [items,setItems,onNodesChange] = useNodesState([])
  useEffect(()=>{
    setItems(nodes.map(node=>({id:node.id,type:'stage',position:{x:node.x,y:node.y},
      selected:selected===node.id,deletable:false,data:{stage:node.stage,status:status[node.id] ?? 'Pending'},
      ariaLabel:labels[node.stage]+' '+(status[node.id] ?? 'Pending')})))
  },[nodes,selected,status,setItems])
  return <section aria-label="Workflow canvas">
    <button type="button" className="button" onClick={()=>setUseNative(value=>!value)}>
      {useNative ? 'Use interactive canvas' : 'Use basic canvas'}
    </button>
    {useNative ? <NativePipelineCanvas {...props}/> : <div className="pipeline-flow" role="region" aria-label="Visual workflow">
      <ReactFlow nodes={items} nodeTypes={nodeTypes} colorMode="dark" onNodesChange={onNodesChange}
        edges={edges.map(edge=>({...edge,id:edge.source+'-'+edge.target,deletable:false}))}
        onNodeClick={(_,node)=>onSelect(node.id)} onNodeDragStop={(_,node)=>onMove(node.id,node.position.x,node.position.y)}
        onConnect={connection=>onConnect(connection.source,connection.target)}
        isValidConnection={({source,target})=>source!==target && !edges.some(edge=>edge.source===source && edge.target===target)}
        deleteKeyCode={null} minZoom={0.15} maxZoom={2} fitView>
        <Background/><Controls showInteractive={false}/>
      </ReactFlow>
    </div>}
  </section>
}
