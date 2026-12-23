import { apiRequest, jsonRequest } from './api.js'

export const activeJob = status => ['queued','running','cancel_requested','publishing'].includes(status)
export const jobLabels = {automl:'Compare models',optimization:'Improve model',evaluation:'Check model',explanation:'Understand predictions',prediction:'Batch prediction',export:'Model export',workflow:'Visual workflow'}
export const statusLabels = {queued:'Waiting to start',running:'In progress',cancel_requested:'Stopping when safe',publishing:'Saving results',succeeded:'Completed',failed:'Could not finish',cancelled:'Cancelled',interrupted:'Needs review',timed_out:'Time limit reached',awaiting_approval:'Waiting for your review'}
export const listJobs = (project,signal) => apiRequest(project ? '/api/projects/'+project+'/jobs' : '/api/jobs',{signal})
function notifyJobs(){if(typeof window!=='undefined')window.dispatchEvent(new Event('pipelinex:jobs-changed'))}
export async function jobResult(id,signal) {
  const result=await apiRequest('/api/jobs/'+id+'/result',{signal})
  releaseIdentity(id)
  return result
}
export async function requestCancel(id) {
  const job=await apiRequest('/api/jobs/'+id+'/cancel',{method:'POST'})
  if(job.status==='cancelled'&&!job.result_reference)releaseIdentity(id)
  notifyJobs()
  return job
}
export async function retryJob(id) {
  try{return await jsonRequest('/api/jobs/'+id+'/retry','POST',{approved:true})}
  finally{notifyJobs()}
}

export function savedWorkPath(job,report) {
  const root='/workspace/data/'+job.dataset_id+'/versions/'+job.version_id
  const query=new URLSearchParams(job.sheet?{sheet:job.sheet}:{})
  if(job.kind==='automl'){
    query.set('run',report.id);query.set('preparation',report.preparation_id)
    if(report.feature_id)query.set('feature',report.feature_id)
    return root+'/automl?'+query
  }
  query.set('result',report.id)
  if(job.kind==='optimization')return root+'/automl/'+report.source_run_id+'/optimization?'+query
  if(job.kind==='workflow'){
    query.set('pipeline',report.pipeline_id)
    return '/workspace/data/'+job.dataset_id+'/pipelines?'+query
  }
  const name={evaluation:'evaluations',explanation:'explanations',prediction:'predictions',export:'exports'}[job.kind]
  return root+'/'+name+'?'+query
}

const keyPrefix='pipelinex.pendingJob.'
const receiptPrefix='pipelinex.jobReceipt.'
function releaseIdentity(id) {
  if(!id)return
  const key=sessionStorage.getItem(receiptPrefix+id)
  if(key)sessionStorage.removeItem(key)
  sessionStorage.removeItem(receiptPrefix+id)
}
async function requestIdentity(body) {
  const bytes=new TextEncoder().encode(JSON.stringify(body))
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('')
  const storageKey=keyPrefix+digest
  const requestId=sessionStorage.getItem(storageKey)||crypto.randomUUID().replaceAll('-','')
  sessionStorage.setItem(storageKey,requestId)
  return {storageKey,requestId}
}

export async function waitForJob(job,signal) {
  signal?.throwIfAborted()
  while(activeJob(job.status)) {
    await new Promise((resolve,reject)=>{
      const abort=()=>{clearTimeout(timer);reject(signal.reason)}
      const timer=setTimeout(()=>{signal?.removeEventListener('abort',abort);resolve()},1500)
      signal?.addEventListener('abort',abort,{once:true})
    })
    job=await apiRequest('/api/jobs/'+job.id,{signal})
  }
  signal?.throwIfAborted()
  if(!job.result_reference&&['failed','cancelled','timed_out'].includes(job.status))releaseIdentity(job.id)
  return job
}

export async function submitJob(dataset,version,sheet,operation) {
  const body={dataset_id:dataset,version_id:version,sheet:sheet||null,approved:true,operation}
  const {storageKey,requestId}=await requestIdentity(body)
  let job
  try{job=await jsonRequest('/api/jobs','POST',{...body,request_id:requestId})}
  finally{notifyJobs()}
  // Keep the original identity through result retrieval, including refresh and
  // a network failure after the server has completed the computation.
  sessionStorage.setItem(receiptPrefix+job.id,storageKey)
  return job
}

export async function runJob(dataset,version,sheet,operation,signal) {
  signal?.throwIfAborted()
  const job=await waitForJob(await submitJob(dataset,version,sheet,operation),signal)
  if(job.result_reference) return jobResult(job.id,signal)
  throw new Error(job.error||statusLabels[job.status]||'The job could not finish. Check Activity.')
}
