import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { checkHealth } from '../services/health'
import { journey, controls } from './Home'

function Article({ title, lead, children }) {
  return <article className="shell article"><h1>{title}</h1><p className="section-lead">{lead}</p>{children}</article>
}

export function Docs() {
  return <Article title="Documentation" lead="A plain-language guide to what PipelineX does today and what comes next.">
    <h2>Start with your goal</h2><p>Explore a spreadsheet to understand what it contains, predict a number such as next month’s sales, or predict a category such as whether a message is spam.</p>
    <h2>The planned workflow</h2><ol>{journey.map(([name, description]) => <li key={name}><strong>{name}.</strong> {description}</li>)}</ol>
    <h2>What is available today?</h2><p>Create an account and a project, then try the workspace setup to choose your goal, describe your data, and decide whether you want guidance. The workspace can save those choices in your browser. Then upload a CSV or XLSX file to inspect your original records and review computed findings.</p>
    <h2>What comes next?</h2><p>You can preview and approve data improvements, restore earlier versions, and download a worksheet. You can explore any version and download charts. You can prepare inputs for predictions using a separate set of records to learn the preparation rules. You can build and compare models, understand predictions, download results, and review saved experiments inside your project.</p>
    <details><summary>Technical details and examples</summary><p>Predicting a number is called regression. Predicting a category is called classification. The column you want to predict is often called the target. Advanced model settings and performance measures are available in the relevant workspaces.</p></details>
    <Link className="button primary" to="/workspace">Try the workspace <ArrowRight size={17}/></Link>
  </Article>
}

export function About() {
  return <Article title="About PipelineX" lead="We’re building PipelineX to help more people answer useful questions with their own data.">
    <h2>Why we’re building it</h2><p>Turning a spreadsheet into a useful answer often takes several tools and a lot of repeated work. PipelineX brings those steps together and explains what each one does.</p>
    <h2>What users should be able to control</h2><ul>{controls.map(item => <li key={item}>{item}</li>)}</ul>
    <h2>Where the project stands</h2><p>PipelineX is in development. Account-based projects, spreadsheet analysis, model development, predictions, exports, and experiment history are available today. The documentation tracks what’s planned for future releases.</p><Link className="button" to="/docs">Read the documentation <ArrowRight size={17}/></Link>
  </Article>
}

export function NotFound() {
  return <Article title="Page not found" lead="This page may have moved, or the address may be incomplete."><Link className="button primary" to="/">Return home <ArrowRight size={17}/></Link></Article>
}

export function Diagnostics() {
  const [status, setStatus] = useState('Checking the API…')
  useEffect(() => {
    const controller = new AbortController()
    checkHealth(controller.signal).then(({ status, service }) => setStatus(status + ' · ' + service)).catch(error => {
      if (error.name !== 'AbortError') setStatus('API unavailable')
    })
    return () => controller.abort()
  }, [])
  return <Article title="Developer diagnostics" lead="Local API connectivity check."><p role="status">{status}</p><Link to="/">Return home</Link></Article>
}
