import { createContext, useContext, useEffect, useState } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { apiRequest, jsonRequest, setCsrf } from '../services/api'

const Auth = createContext(null)
function clearWorkspace() {
  for (const storage of [sessionStorage, localStorage]) {
    for (const key of Object.keys(storage)) if (key.startsWith('pipelinex.')) storage.removeItem(key)
  }
}
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error,setError]=useState('')
  const [attempt,setAttempt]=useState(0)
  function forget() { setCsrf(''); setUser(null); setError(''); clearWorkspace() }
  function accept(result) { setCsrf(result.csrf); setUser(result.user); setError('') }
  useEffect(() => {
    const controller=new AbortController()
    setLoading(true)
    setError('')
    apiRequest('/api/auth/me',{signal:controller.signal}).then(result=>{
      if(!controller.signal.aborted)accept(result)
    }).catch(reason=>{
      if(controller.signal.aborted||reason.name==='AbortError')return
      if(reason.status===401)forget()
      else setError(reason.message)
    }).finally(()=>{if(!controller.signal.aborted)setLoading(false)})
    window.addEventListener('pipelinex:expired', forget)
    return () => {controller.abort();window.removeEventListener('pipelinex:expired', forget)}
  }, [attempt])
  async function login(body) { const result = await jsonRequest('/api/auth/login','POST',body); clearWorkspace(); accept(result) }
  async function register(body) { await jsonRequest('/api/auth/register','POST',body); await login({email: body.email, password: body.password}) }
  async function logout() { await apiRequest('/api/auth/logout',{method:'POST'}); forget() }
  async function changePassword(body) { await jsonRequest('/api/auth/change-password','POST',body); forget() }
  return <Auth.Provider value={{user,loading,error,retry:()=>setAttempt(value=>value+1),login,register,logout,changePassword}}>{children}</Auth.Provider>
}
export const useAuth = () => useContext(Auth)
export function ProtectedRoute() {
  const {user,loading,error,retry} = useAuth()
  const location = useLocation()
  if (loading) return <p role="status" className="shell notice">Opening your account…</p>
  if(error&&!user)return <section className="shell workspace"><h1>Your account could not be reached.</h1><p role="alert">{error}</p><button className="button" onClick={retry}>Try again</button></section>
  return user ? <Outlet/> : <Navigate to="/login" state={{from:location.pathname+location.search}} replace/>
}
