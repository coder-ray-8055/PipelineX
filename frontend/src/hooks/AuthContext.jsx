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
  function forget() { setCsrf(''); setUser(null); clearWorkspace() }
  function accept(result) { setCsrf(result.csrf); setUser(result.user) }
  useEffect(() => {
    apiRequest('/api/auth/me').then(accept).catch(forget).finally(() => setLoading(false))
    window.addEventListener('pipelinex:expired', forget)
    return () => window.removeEventListener('pipelinex:expired', forget)
  }, [])
  async function login(body) { const result = await jsonRequest('/api/auth/login','POST',body); clearWorkspace(); accept(result) }
  async function register(body) { await jsonRequest('/api/auth/register','POST',body); await login({email: body.email, password: body.password}) }
  async function logout() { await apiRequest('/api/auth/logout',{method:'POST'}); forget() }
  async function changePassword(body) { await jsonRequest('/api/auth/change-password','POST',body); forget() }
  return <Auth.Provider value={{user,loading,login,register,logout,changePassword}}>{children}</Auth.Provider>
}
export const useAuth = () => useContext(Auth)
export function ProtectedRoute() {
  const {user,loading} = useAuth()
  const location = useLocation()
  if (loading) return <p role="status" className="shell notice">Opening your account…</p>
  return user ? <Outlet/> : <Navigate to="/login" state={{from:location.pathname+location.search}} replace/>
}
