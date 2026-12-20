import {useEffect,useState} from 'react'
import { Link, useParams } from 'react-router-dom'
import { Activity } from 'lucide-react'
import { activeJob,jobLabels,statusLabels,listJobs,requestCancel,retryJob,jobResult,savedWorkPath } from '../services/jobs'

export function useJobs(project,enabled=true) {
  const [jobs,setJobs]=useState(null),[error,setError]=useState('')
  useEffect(()=>{
    if(!enabled){setJobs(null);return}
    let active=true,timer
    async function refresh(){
      try{const result=await listJobs(project);if(active){setJobs(result);setError('')}}catch(e){if(active)setError(e.message)}
      finally{if(active)timer=setTimeout(refresh,2000)}
    }
    refresh()
    return()=>{active=false;clearTimeout(timer)}
  },[project,enabled])
  return {jobs,error,setJobs}
}
export function ActivityLink({enabled}) {
  const {jobs}=useJobs(null,enabled)
  if(!enabled)return null
  const count=jobs?.filter(job=>activeJob(job.status)).length||0
  return <Link className="activity-link" to="/activity" aria-label={count?`Activity, ${count} active jobs`:'Activity'}><Activity size={16}/><span>Activity</span>{count>0&&<span className="job-count">{count}</span>}</Link>
}
function ResultLink({job,report}) {
  return <Link className="button" to={savedWorkPath(job,report)}>Open saved work</Link>
}
export default function JobHistory(){
  const {projectId}=useParams(),{jobs,error}=useJobs(projectId),[actionError,setActionError]=useState(''),[busy,setBusy]=useState(null),[opened,setOpened]=useState(null)
  async function action(id,operation){setBusy(id);setActionError('');try{await operation()}catch(e){setActionError(e.message)}finally{setBusy(null)}}
  return <section className="shell workspace"><p className="eyebrow">Saved activity</p><h1>Your work in progress.</h1><p className="section-lead">Your submitted work continues while the local service is running. Return here to review completed results or stop waiting work.</p>
    {projectId&&<Link to={'/projects/'+projectId}>Back to project</Link>}{(error||actionError)&&<p className="error" role="alert">{actionError||error}</p>}
    {jobs===null?<p role="status">Opening activity…</p>:!jobs.length?<div className="data-panel"><p>No background jobs yet.</p><Link to="/projects">Open a project</Link></div>:<div className="job-list data-panel">{jobs.map(job=><article className="project-row" key={job.id}><div className="job-heading"><h2>{jobLabels[job.kind]}</h2><span className={'job-status '+job.status}>{statusLabels[job.status]}</span></div><p>{new Date(job.created_at).toLocaleString()}</p>
      {(activeJob(job.status)||job.status==='awaiting_approval')&&<div className="job-progress"><progress aria-label="Job progress" {...(job.progress?.total?{value:job.progress.completed,max:job.progress.total}:{})}/><p>{job.progress?.total?`${job.progress.completed} of ${job.progress.total} stages`:job.progress?.message}</p></div>}
      {job.error&&<p>{job.error}</p>}
      <div className="workspace-actions">{['queued','running','awaiting_approval'].includes(job.status)&&<button className="button" disabled={busy===job.id} onClick={()=>action(job.id,()=>requestCancel(job.id))}>Cancel job</button>}{(job.retryable||job.status==='awaiting_approval')&&<button className="button" disabled={busy===job.id} onClick={()=>action(job.id,()=>retryJob(job.id))}>Review and continue</button>}{job.result_reference&&!activeJob(job.status)&&<button className="button primary" disabled={busy===job.id} onClick={()=>action(job.id,async()=>setOpened({job,report:await jobResult(job.id)}))}>View result</button>}<Link className="button" to={'/projects/'+job.project_id}>Project</Link></div>
    </article>)}</div>}
    {opened&&<div className="data-panel"><h2>{jobLabels[opened.job.kind]} result</h2><p>{statusLabels[opened.job.status]}</p><ResultLink {...opened}/><details><summary>Technical details</summary><pre className="experiment-json">{JSON.stringify(opened.report,null,2)}</pre></details></div>}
  </section>
}
