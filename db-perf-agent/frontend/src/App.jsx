import { useState, useEffect } from 'react'
import { getToken, getUser, clearAuth } from './lib/authFetch'
import LoginPage from './components/LoginPage'
import DashboardPage from './components/DashboardPage'
import TriagePage from './components/TriagePage'
import SessionHistoryPage from './components/SessionHistoryPage'

const NAV = [
  { id: 'dashboard', label: 'Dashboard', icon: '🏠' },
  { id: 'triage', label: 'New Triage', icon: '⚡' },
  { id: 'sessions', label: 'History', icon: '📁' },
]

function Sidebar({ activePage, onNavigate, user, onLogout }) {
  return (
    <aside className="w-56 bg-[#080d1a] border-r border-slate-700/40 flex flex-col shrink-0">
      {/* Logo */}
      <div className="px-4 py-5 border-b border-slate-700/40">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-cyan-500/20 border border-cyan-500/30 flex items-center justify-center text-lg">🔍</div>
          <div>
            <p className="text-white font-bold text-sm leading-tight">DB Perf Agent</p>
            <p className="text-slate-500 text-xs">AI Triage Platform</p>
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-2 py-4 space-y-0.5">
        {NAV.map(item => (
          <button key={item.id} onClick={() => onNavigate(item.id)}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors text-left
              ${activePage === item.id ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30' : 'text-slate-400 hover:text-white hover:bg-slate-700/40'}`}>
            <span className="text-base">{item.icon}</span>
            {item.label}
          </button>
        ))}
      </nav>

      {/* Agent pipeline info */}
      <div className="px-4 py-4 border-t border-slate-700/40 space-y-2">
        <p className="text-xs text-slate-600 font-semibold uppercase tracking-wider">Pipeline</p>
        {['Parser', 'Classifier', 'Runbook Gen'].map((n, i) => (
          <div key={n} className="flex items-center gap-2 text-xs text-slate-500">
            <span className="w-4 h-4 rounded-full bg-slate-700 text-slate-400 flex items-center justify-center text-xs font-bold">{i + 1}</span>
            {n}
          </div>
        ))}
      </div>

      {/* User */}
      <div className="px-4 py-3 border-t border-slate-700/40">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-full bg-cyan-500/30 flex items-center justify-center text-xs font-bold text-cyan-300">
              {user?.username?.[0]?.toUpperCase()}
            </div>
            <span className="text-xs text-slate-300">{user?.username}</span>
          </div>
          <button onClick={onLogout} className="text-xs text-slate-600 hover:text-slate-400 transition-colors" title="Sign out">⏻</button>
        </div>
      </div>
    </aside>
  )
}

export default function App() {
  const [user, setUser] = useState(null)
  const [activePage, setActivePage] = useState('dashboard')

  useEffect(() => {
    if (getToken()) setUser(getUser())
    const handler = () => setUser(null)
    window.addEventListener('dp:unauthorized', handler)
    return () => window.removeEventListener('dp:unauthorized', handler)
  }, [])

  const logout = () => { clearAuth(); setUser(null) }

  if (!user) return <LoginPage onLogin={(username) => setUser({ username })} />

  return (
    <div className="flex h-screen overflow-hidden bg-[#060b18]">
      <Sidebar activePage={activePage} onNavigate={setActivePage} user={user} onLogout={logout} />
      <main className="flex-1 overflow-y-auto">
        {activePage === 'dashboard' && <DashboardPage onNavigate={setActivePage} />}
        {activePage === 'triage' && <TriagePage />}
        {activePage === 'sessions' && <SessionHistoryPage />}
      </main>
    </div>
  )
}
