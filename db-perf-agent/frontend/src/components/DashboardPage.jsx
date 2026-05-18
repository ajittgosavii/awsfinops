import { useState, useEffect } from 'react'
import { authFetch } from '../lib/authFetch'
import SeverityBadge from './shared/SeverityBadge'

const SEVERITY_ORDER = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 }

export default function DashboardPage({ onNavigate }) {
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    authFetch('/api/triage/sessions')
      .then(r => r.json())
      .then(d => { setSessions(d.sessions || []); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  const stats = {
    total: sessions.length,
    critical: sessions.filter(s => s.overall_severity === 'CRITICAL').length,
    rds: sessions.filter(s => s.source_format === 'rds_pi').length,
    oracle: sessions.filter(s => s.source_format === 'oracle_awr').length,
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white">Dashboard</h2>
        <p className="text-sm text-slate-400 mt-1">DB Performance Triage — AI-powered query classification</p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Total Analyses', value: stats.total, icon: '🔍', color: 'text-cyan-400' },
          { label: 'Critical Issues', value: stats.critical, icon: '🚨', color: 'text-red-400' },
          { label: 'RDS Sessions', value: stats.rds, icon: '☁️', color: 'text-green-400' },
          { label: 'Oracle Sessions', value: stats.oracle, icon: '🔶', color: 'text-orange-400' },
        ].map(s => (
          <div key={s.label} className="card p-5">
            <div className="flex items-center gap-3">
              <span className="text-2xl">{s.icon}</span>
              <div>
                <p className={`text-2xl font-bold ${s.color}`}>{s.value}</p>
                <p className="text-xs text-slate-500">{s.label}</p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Quick start */}
      <div className="card p-6 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <h3 className="font-bold text-white text-lg">Start a New Triage</h3>
          <p className="text-slate-400 text-sm mt-1">
            Upload RDS Performance Insights JSON or Oracle AWR text to classify slow queries and generate runbooks.
          </p>
          <div className="flex flex-wrap gap-3 mt-3 text-xs text-slate-400">
            <span>✓ Missing Index detection</span>
            <span>✓ Lock Contention analysis</span>
            <span>✓ Bad Join Order</span>
            <span>✓ Stale Statistics</span>
            <span>✓ Step-by-step runbooks</span>
            <span>✓ Communication templates</span>
          </div>
        </div>
        <button onClick={() => onNavigate('triage')} className="btn-primary shrink-0 px-6 py-3 text-base">
          ⚡ New Analysis
        </button>
      </div>

      {/* Pipeline overview */}
      <div className="card p-5">
        <h3 className="font-semibold text-white mb-4">LangGraph Agent Pipeline</h3>
        <div className="flex items-center gap-2 flex-wrap">
          {[
            { label: '📄 Parser', desc: 'Detects RDS PI or Oracle AWR format, extracts top queries' },
            { label: '🤖 Classifier', desc: 'GPT-4o classifies each query by root cause & severity' },
            { label: '📋 Runbook', desc: 'Generates step-by-step diagnostic SQL + comms templates' },
          ].map((n, i) => (
            <div key={i} className="flex items-center gap-2">
              <div className="bg-[#0d1525] border border-cyan-500/30 rounded-xl p-4 flex-1 min-w-[160px]">
                <p className="font-semibold text-white text-sm">{n.label}</p>
                <p className="text-xs text-slate-400 mt-1">{n.desc}</p>
              </div>
              {i < 2 && <span className="text-cyan-500 text-xl shrink-0">→</span>}
            </div>
          ))}
        </div>
      </div>

      {/* Recent sessions */}
      {!loading && sessions.length > 0 && (
        <div className="card overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-700/40 flex items-center justify-between">
            <h3 className="font-semibold text-white">Recent Sessions</h3>
            <button onClick={() => onNavigate('sessions')} className="text-xs text-cyan-400 hover:text-cyan-300">View all →</button>
          </div>
          <div className="divide-y divide-slate-700/20">
            {sessions.slice(0, 5).map(s => (
              <div key={s.id} className="px-5 py-3 flex items-center gap-4 text-sm hover:bg-slate-700/10">
                <span className="font-mono text-xs text-cyan-400 w-16">{s.id}</span>
                <span className="text-slate-300 flex-1 truncate">{s.db_name || 'Unknown DB'}</span>
                <span className="text-xs text-slate-500">{s.source_format === 'rds_pi' ? 'RDS PI' : 'Oracle AWR'}</span>
                {s.overall_severity && <SeverityBadge severity={s.overall_severity} />}
                <span className="text-xs text-slate-500">{s.created_at?.slice(0, 10)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {!loading && sessions.length === 0 && (
        <div className="card p-10 text-center">
          <div className="text-4xl mb-3">🔍</div>
          <p className="text-slate-400">No analyses yet. Start by uploading your first Performance Insights or AWR file.</p>
          <button onClick={() => onNavigate('triage')} className="btn-primary mt-4">Run First Analysis</button>
        </div>
      )}
    </div>
  )
}
