import {Link} from 'react-router-dom'
import {Activity} from 'lucide-react'
import {useActivity} from '../hooks/ActivityContext'
import {activeJob} from '../services/jobs'

export default function ActivityLink() {
  const activity=useActivity()
  if(!activity)return null
  const count=activity.jobs?.filter(job=>activeJob(job.status)).length||0
  return <Link className="activity-link" to="/activity" aria-label={count?`Activity ${count} active ${count===1?'job':'jobs'}`:'Activity'}><Activity size={16}/><span>Activity</span>{count>0&&<>{' '}<span className="job-count">{count}</span></>}</Link>
}
