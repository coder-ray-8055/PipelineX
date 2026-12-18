import {useRef} from 'react'
import {labels} from '../pages/pipelineGraph'

export default function PipelineCanvas({nodes,edges,selected,status,onSelect,onMove}) {
  const drag = useRef(null)
  const positions = Object.fromEntries(nodes.map(node=>[node.id,node]))
  const width = Math.max(680,...nodes.map(node=>node.x+220))
  const height = Math.max(310,...nodes.map(node=>node.y+110))
  return <div className="pipeline-canvas" role="region" aria-label="Visual workflow" tabIndex={0}>
    <div className="pipeline-grid" style={{width,height}}>
      <svg width={width} height={height} aria-hidden="true">
        {edges.map(({source,target})=>{
          const a=positions[source], b=positions[target]
          if (!a || !b) return null
          const x=a.x+176,y=a.y+33,u=b.x,v=b.y+33
          return <path key={source+'-'+target} d={'M '+x+' '+y+' C '+(x+50)+' '+y+', '+(u-50)+' '+v+', '+u+' '+v}/>
        })}
      </svg>
      {nodes.map(node=><button key={node.id} type="button" className="pipeline-node"
        aria-pressed={selected===node.id} style={{left:node.x,top:node.y}}
        onClick={()=>onSelect(node.id)}
        onPointerDown={event=>{
          if (event.button!==0) return
          event.currentTarget.setPointerCapture(event.pointerId)
          drag.current={id:node.id,x:event.clientX,y:event.clientY,left:node.x,top:node.y}
        }}
        onPointerUp={()=>{drag.current=null}} onPointerCancel={()=>{drag.current=null}}
        onPointerMove={event=>{
          const origin=drag.current
          if (origin?.id===node.id) onMove(node.id,Math.max(0,origin.left+event.clientX-origin.x),
            Math.max(0,origin.top+event.clientY-origin.y))
        }}>
        <strong>{labels[node.stage]}</strong><span>{status[node.id] ?? 'Pending'}</span>
      </button>)}
    </div>
  </div>
}
