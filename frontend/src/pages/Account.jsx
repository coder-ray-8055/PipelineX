import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/AuthContext'

export function SignIn({register=false}) {
  const auth = useAuth(), navigate = useNavigate(), location = useLocation()
  const [error,setError] = useState(''), [busy,setBusy] = useState(false)
  if (auth.user) return <Navigate to="/projects" replace/>
  async function submit(event) {
    event.preventDefault(); setError(''); setBusy(true)
    const body = Object.fromEntries(new FormData(event.currentTarget))
    try { await (register ? auth.register(body) : auth.login(body)); navigate(location.state?.from || '/projects',{replace:true}) }
    catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return <section className="shell workspace"><p className="eyebrow">PipelineX account</p><h1>{register?'Create your account':'Welcome back'}</h1><p className="section-lead">Keep your spreadsheets and experiments together in your private projects.</p>
    <form className="data-panel account-form" onSubmit={submit}>
      {register && <label className="data-field">Your name<input name="display_name" required maxLength={100} autoComplete="name"/></label>}
      <label className="data-field">Email<input name="email" type="email" required autoComplete="email"/></label>
      <label className="data-field">Password<input name="password" type="password" required minLength={register?12:1} maxLength={256} autoComplete={register?'new-password':'current-password'}/></label>
      {register && <p>Use at least 12 characters.</p>}{error && <p role="alert" className="error">{error}</p>}
      <button className="button primary" disabled={busy}>{busy?'Please wait…':register?'Create account':'Sign in'}</button>
    </form><p>{register?<Link to="/login">Already have an account? Sign in</Link>:<Link to="/register">New to PipelineX? Create an account</Link>}</p></section>
}
export function Account() {
  const auth=useAuth(), navigate=useNavigate()
  const [error,setError]=useState(''), [busy,setBusy]=useState(false)
  async function run(operation) { setBusy(true);setError('');try{await operation();navigate('/login')}catch(e){setError(e.message)}finally{setBusy(false)} }
  return <section className="shell workspace"><h1>Your account</h1><p className="section-lead">{auth.user.display_name} · {auth.user.email}</p><button className="button" disabled={busy} onClick={()=>run(auth.logout)}>Sign out</button>
    <form className="data-panel account-form" onSubmit={event=>{event.preventDefault();const body=Object.fromEntries(new FormData(event.currentTarget));run(()=>auth.changePassword(body))}}>
      <h2>Change password</h2><p>This signs you out of all sessions.</p><label className="data-field">Current password<input type="password" name="current_password" required autoComplete="current-password"/></label><label className="data-field">New password<input type="password" name="new_password" minLength={12} required autoComplete="new-password"/></label><button className="button primary" disabled={busy}>Change password</button>
    </form>{error && <p role="alert" className="error">{error}</p>}</section>
}
