import { useState } from 'react'
import { setAuth } from '../lib/authFetch'

export default function LoginPage({ onLogin }) {
  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail || 'Login failed') }
      const d = await res.json()
      setAuth(d.access_token, d.username)
      onLogin(d.username)
    } catch (e) {
      setError(e.message)
    }
    setLoading(false)
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#060b18]">
      <div className="w-full max-w-sm">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-cyan-500/20 border border-cyan-500/30 text-3xl mb-4">🔍</div>
          <h1 className="text-2xl font-bold text-white">DB Perf AI Agent</h1>
          <p className="text-slate-400 text-sm mt-1">Database Performance Triage Platform</p>
        </div>

        <form onSubmit={submit} className="card p-6 space-y-4">
          <div>
            <label className="block text-xs text-slate-400 font-semibold mb-2">Username</label>
            <input type="text" value={username} onChange={e => setUsername(e.target.value)}
              className="input-field w-full" placeholder="admin" required />
          </div>
          <div>
            <label className="block text-xs text-slate-400 font-semibold mb-2">Password</label>
            <input type="password" value={password} onChange={e => setPassword(e.target.value)}
              className="input-field w-full" placeholder="••••••••••" required />
          </div>
          {error && <p className="text-red-400 text-xs bg-red-500/10 border border-red-500/30 rounded-lg p-2">{error}</p>}
          <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
            {loading ? 'Signing in…' : 'Sign In →'}
          </button>
        </form>

        <div className="mt-4 card p-4">
          <p className="text-xs text-slate-500 font-semibold mb-2">Demo credentials</p>
          <div className="space-y-1 text-xs font-mono">
            {[['admin', 'dbperf2025'], ['dba', 'dba2025'], ['analyst', 'analyst2025']].map(([u, p]) => (
              <div key={u} className="flex gap-3 text-slate-400">
                <span className="text-cyan-400 w-14">{u}</span>
                <span>{p}</span>
              </div>
            ))}
          </div>
        </div>

        <p className="text-center text-xs text-slate-600 mt-4">
          Powered by LangGraph + OpenAI GPT-4o
        </p>
      </div>
    </div>
  )
}
