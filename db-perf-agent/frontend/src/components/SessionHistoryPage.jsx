import { useState, useEffect } from 'react'
import { authFetch } from '../lib/authFetch'
import SeverityBadge from './shared/SeverityBadge'
import RunbookViewer from './triage/RunbookViewer'
import CommTemplatePanel from './triage/CommTemplatePanel'
import QueryClassificationTable from './triage/QueryClassificationTable'

export default function SessionHistoryPage() {
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [selectedIdx, setSelectedIdx] = useState(0)
  const [rightTab, setRightTab] = useState('runbook')

  const loadSessions = () => {
    setLoading(true)
    authFetch('/api/triage/sessions')
      .then(r => r.json())
      .then(d => { setSessions(d.sessions || []); setLoading(false) })
      .catch(() => setLoading(false))
  }

  useEffect(() => { loadSessions() }, [])

  const openDetail = async (session) => {
    setSelected(session.id)
    setDetailLoading(true)
    setDetail(null)
    try {
      const res = await authFetch(`/api/triage/sessions/${session.id}`)
      const d = await res.json()
      setDetail(d.result || d)
      setSelectedIdx(0)
    } catch (_) {}
    setDetailLoading(false)
  }

  const deleteSession = async (id, e) => {
    e.stopPropagation()
    if (!confirm('Delete this session?')) return
    await authFetch(`/api/triage/sessions/${id}`, { method: 'DELETE' })
    if (selected === id) { setSelected(null); setDetail(null) }
    loadSessions()
  }

  return (
    <div className="p-6 flex gap-5 h-[calc(100vh-120px)]">
      {/* Sessions list */}
      <div className="w-80 shrink-0 flex flex-col gap-4">
        <h2 className="text-lg font-bold text-white">Session History</h2>
        <div className="card flex-1 overflow-y-auto">
          {loading && <div className="p-5 text-center text-slate-500">Loading…</div>}
          {!loading && sessions.length === 0 && (
            <div className="p-8 text-center"><p className="text-slate-400 text-sm">No sessions yet.</p></div>
          )}
          {sessions.map(s => (
            <div key={s.id} onClick={() => openDetail(s)}
              className={`px-4 py-3 border-b border-slate-700/20 cursor-pointer transition-colors ${selected === s.id ? 'bg-cyan-500/10' : 'hover:bg-slate-700/10'}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs text-cyan-400">{s.id}</span>
                <div className="flex items-center gap-1">
                  {s.overall_severity && <SeverityBadge severity={s.overall_severity} />}
                  <button onClick={(e) => deleteSession(s.id, e)}
                    className="text-slate-600 hover:text-red-400 text-xs px-1 transition-colors">✕</button>
                </div>
              </div>
              <p className="text-sm text-white mt-1 truncate">{s.db_name || 'Unknown DB'}</p>
              <div className="flex items-center gap-2 mt-1 text-xs text-slate-500">
                <span>{s.source_format === 'rds_pi' ? 'RDS PI' : 'Oracle AWR'}</span>
                <span>•</span>
                <span>{s.query_count} queries</span>
                <span>•</span>
                <span>{s.created_at?.slice(0, 10)}</span>
              </div>
              {s.top_root_causes?.length > 0 && (
                <div className="flex flex-wrap gap-1 mt-2">
                  {s.top_root_causes.slice(0, 2).map(rc => (
                    <span key={rc} className="px-1.5 py-0.5 text-xs bg-slate-700/60 text-slate-400 rounded">
                      {rc.replace(/_/g, ' ')}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Detail panel */}
      <div className="flex-1 overflow-y-auto space-y-4">
        {!selected && (
          <div className="h-full flex items-center justify-center">
            <div className="text-center">
              <div className="text-5xl mb-4">📋</div>
              <p className="text-slate-400">Select a session to view detailed results</p>
            </div>
          </div>
        )}
        {detailLoading && (
          <div className="card p-10 text-center">
            <div className="animate-spin w-8 h-8 border-2 border-slate-600 border-t-cyan-500 rounded-full mx-auto" />
            <p className="text-slate-400 mt-3">Loading session…</p>
          </div>
        )}
        {detail && !detailLoading && (
          <>
            <QueryClassificationTable
              classified={detail.classified_queries || []}
              selectedIdx={selectedIdx}
              onSelect={setSelectedIdx}
            />
            <div className="flex gap-1 bg-[#0d1525] rounded-lg p-1 w-fit">
              {[['runbook', '📋 Runbook'], ['comms', '📧 Comm Templates']].map(([t, label]) => (
                <button key={t} onClick={() => setRightTab(t)}
                  className={`px-4 py-1.5 text-sm rounded-md font-medium transition-colors ${rightTab === t ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}>
                  {label}
                </button>
              ))}
            </div>
            {rightTab === 'runbook' && (
              <RunbookViewer classified={detail.classified_queries || []} selectedIdx={selectedIdx} runbooks={detail.runbooks || {}} />
            )}
            {rightTab === 'comms' && (
              <CommTemplatePanel templates={detail.comm_templates || []} />
            )}
          </>
        )}
      </div>
    </div>
  )
}
