import {useState} from 'react'
import {datasetRequest} from '../services/datasets'
import {OperationEditor} from './CleaningControls'
import {Approvals,Comparison} from './CleaningResult'
import {canApply,editPlan,methods,operation,operationPayload,withPreview} from '../pages/cleaningPlan'

export default function BuilderCleaning({datasetId,sheet,version,columns,config,onChange}) {
  const [state,setState]=useState(()=>editPlan({},[]))
  const [busy,setBusy]=useState(false)
  function edit(operations) {
    setState(editPlan(state,operations))
    onChange({})
  }
  async function preview() {
    setBusy(true)
    try {
      const plan={source_version:version,sheet,operations:state.operations.map(operationPayload)}
      const result=await datasetRequest('/'+datasetId+'/cleaning/preview',{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(plan),
      })
      setState(withPreview(state,{...result,plan}))
    } catch (error) {setState({...state,error:error.message})}
    finally {setBusy(false)}
  }
  return <fieldset disabled={busy}>
    {config.approved && <p role="status">Cleaning preview approved. Run this stage to apply it.</p>}
    <label className="data-field">Add a cleaning operation<select value="" disabled={!version || state.operations.length>=20}
      onChange={event=>edit([...state.operations,operation(crypto.randomUUID(),event.target.value,
        event.target.value==='reorder' ? columns : [])])}>
      <option value="">Choose an operation</option>{Object.entries(methods).map(([value,label])=><option key={value} value={value}>{label}</option>)}
    </select></label>
    {state.operations.map((entry,index)=><OperationEditor key={entry.id} entry={entry} index={index} total={state.operations.length}
      names={columns} choices={Object.keys(methods)} onChange={value=>edit(state.operations.map((item,i)=>i===index ? value : item))}
      onRemove={()=>edit(state.operations.filter((_,i)=>i!==index))} onMove={delta=>{
        const ordered=[...state.operations]
        const [item]=ordered.splice(index,1)
        ordered.splice(index+delta,0,item)
        edit(ordered)
      }}/>)}
    <button className="button" disabled={!state.operations.length} onClick={preview}>Preview cleaning changes</button>
    {state.error && <p className="error" role="alert">{state.error}</p>}
    {state.preview && <>
      <Comparison heading="Review the cleaning preview" change={state.preview}/>
      <Approvals state={state} setFlag={(flag,value)=>{
        setState({...state,[flag]:value})
        onChange({})
      }}/>
      <button className="button" disabled={!canApply(state)} onClick={()=>{
        const {source_version,sheet,...plan}=state.preview.plan
        onChange({...plan,approved:true,preview_token:state.preview.preview_token,
          confirm_removal:state.confirm_removal,confirm_target:state.confirm_target})
      }}>Use approved preview</button>
    </>}
  </fieldset>
}
