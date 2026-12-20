import { useEffect, useRef } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../hooks/AuthContext'
import { ActivityLink } from '../pages/JobHistory'
import { AssistantPanel } from '../pages/AssistantWorkspace'
import { ArrowUpRight, Menu } from 'lucide-react'

const links = [['Features', '/#features'], ['How it works', '/#how-it-works'], ['Documentation', '/docs'], ['About', '/about']]

export function Brand() {
  return <Link to="/" className="brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M7 24V8h8l9 16M15 16l9-8" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"/><circle cx="24" cy="8" r="2.5" fill="currentColor"/><circle cx="24" cy="24" r="2.5" fill="currentColor"/></svg>PipelineX</Link>
}

export function Layout() {
  const { user } = useAuth()
  const accountLinks = user ? [['My projects', '/projects'], ['Account', '/account']] : [['Sign in', '/login']]
  const { pathname, hash, key, search } = useLocation()
  const match=pathname.match(/^\/workspace\/data\/([a-f0-9]{32})(?:\/versions\/([^/]+))?/)
  const query=new URLSearchParams(search)
  const contextualDataset=match?.[1]||(pathname==='/workspace/data'?query.get('dataset'):null)
  const menu = useRef(null)
  const main = useRef(null)
  useEffect(() => {
    menu.current.open = false
    const target = hash && document.getElementById(hash.slice(1))
    if (target) {
      target.focus({ preventScroll: true })
      target.scrollIntoView()
    } else {
      window.scrollTo(0, 0)
      if (key !== 'default') main.current.focus({ preventScroll: true })
    }
  }, [pathname, hash, key])
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <header className="site-header"><div className="shell nav">
      <Brand />
      <nav className="desktop-nav" aria-label="Main navigation">{[...links, ...accountLinks].map(([label, path]) => <Link key={label} to={path} aria-current={path === pathname ? 'page' : undefined}>{label}</Link>)}</nav>
      <ActivityLink enabled={Boolean(user)}/><Link className="button nav-cta" to="/projects">Get started <ArrowUpRight size={15}/></Link>
      <details className="mobile-nav" ref={menu} onKeyDown={event => {
        if (event.key === 'Escape') {
          menu.current.open = false
          menu.current.querySelector('summary').focus()
        }
      }}><summary><Menu size={20}/> Menu</summary><nav aria-label="Mobile navigation">{[...links, ...accountLinks, ...(user?[['Activity','/activity']]:[]), ['Get started', '/projects']].map(([label, path]) => <Link key={label} to={path}>{label}</Link>)}</nav></details>
    </div></header>
    <main id="main" tabIndex={-1} ref={main}><Outlet /></main>
    {user&&contextualDataset&&<AssistantPanel key={pathname+search} dataset={contextualDataset} version={match?.[2]||query.get('version')} sheet={query.get('sheet')}/>}
    <footer className="shell footer"><div><Brand/><p>From raw data to intelligent models.</p></div><nav aria-label="Footer navigation">{[...links, ['Workspace', '/workspace']].map(([label, path]) => <Link key={label} to={path}>{label}</Link>)}</nav><span>PipelineX · A project in development</span></footer>
  </>
}

