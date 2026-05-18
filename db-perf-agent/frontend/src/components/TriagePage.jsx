import { useState } from 'react'
import { authFetch } from '../lib/authFetch'
import { readSSEStream } from '../lib/streamParse'
import UploadPanel from './triage/UploadPanel'
import StreamingProgress from './triage/StreamingProgress'
import QueryClassificationTable from './triage/QueryClassificationTable'
import RunbookViewer from './triage/RunbookViewer'
import CommTemplatePanel from './triage/CommTemplatePanel'
import SeverityBadge from './shared/SeverityBadge'

export default function TriagePage() {
  const [phase, setPhase] = useState('upload') // upload | streaming | results
  const [loading, setLoading] = useState(false)
  const [events, setEvents] = useState([])
  const [result, setResult] = useState(null)
  const [selectedIdx, setSelectedIdx] = useState(0)
  const [rightTab, setRightTab] = useState('runbook')
  const [error, setError] = useState(null)

  const analyze = async (content, filename) => {
    setLoading(true)
    setError(null)
    setEvents([])
    setResult(null)
    setSelectedIdx(0)
    setPhase('streaming')

    try {
      const res = await authFetch('/api/triage/analyze', {
        method: 'POST',
        body: JSON.stringify({ content, filename }),
      })

      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || `HTTP ${res.status}`)
      }

      await readSSEStream(
        res,
        (data) => {
          setEvents(prev => [...prev, data])
          if (data.type === 'result') {
            setResult(data.data)
            setPhase('results')
            setLoading(false)
          }
          if (data.type === 'error') {
            setError(data.message)
            setLoading(false)
          }
        },
        () => setLoading(false)
      )
    } catch (e) {
      setError(e.message)
      setPhase('upload')
      setLoading(false)
    }
  }

  const reset = () => {
    setPhase('upload')
    setEvents([])
    setResult(null)
    setError(null)
    setLoading(false)
  }

  if (phase === 'upload') {
    return (
      <div className="p-6">
        {error && (
          <div className="max-w-2xl mx-auto mb-4 bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-red-400 text-sm">
            ⚠ {error}
          </div>
        )}
        <UploadPanel onAnalyze={analyze} loading={loading} />
      </div>
    )
  }

  if (phase === 'streaming') {
    return (
      <div className="p-6">
        <div className="max-w-2xl mx-auto mb-4 flex items-center justify-between">
          <h2 className="text-white font-semibold">Running Analysis…</h2>
          <button onClick={reset} className="btn-ghost text-sm">✕ Cancel</button>
        </div>
        <StreamingProgress events={events} />
      </div>
    )
  }

  // Results phase
  const classified = result?.classified_queries || []
  const runbooks = result?.runbooks || {}
  const commTemplates = result?.comm_templates || []

  return (
    <div className="p-6 space-y-5">
      {/* Header bar */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <h2 className="text-white font-bold text-lg">Analysis Results</h2>
          {result?.overall_severity && <SeverityBadge severity={result.overall_severity} size="lg" />}
          {result?.db_name && <span className="text-xs text-slate-400 font-mono">🗄 {result.db_name}</span>}
          {result?.source_format && (
            <span className="text-xs px-2 py-0.5 rounded bg-slate-700 text-slate-300">
              {result.source_format === 'rds_pi' ? 'RDS PI' : 'Oracle AWR'}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">Session: <span className="text-cyan-400 font-mono">{result?.session_id}</span></span>
          <button onClick={reset} className="btn-ghost text-sm">⟵ New Analysis</button>
        </div>
      </div>

      {/* Root cause summary chips */}
      {result?.top_root_causes?.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {result.top_root_causes.map(rc => (
            <span key={rc} className="px-3 py-1 rounded-full text-xs font-semibold bg-slate-700/60 text-slate-300 border border-slate-600/40">
              {rc.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())}
            </span>
          ))}
        </div>
      )}

      {/* Query table */}
      <QueryClassificationTable
        classified={classified}
        selectedIdx={selectedIdx}
        onSelect={setSelectedIdx}
      />

      {/* Right panel: Runbook | Comm Templates */}
      <div className="space-y-3">
        <div className="flex gap-1 bg-[#0d1525] rounded-lg p-1 w-fit">
          {[['runbook', '📋 Runbook'], ['comms', '📧 Communication Templates']].map(([t, label]) => (
            <button key={t} onClick={() => setRightTab(t)}
              className={`px-4 py-1.5 text-sm rounded-md font-medium transition-colors ${rightTab === t ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}>
              {label}
            </button>
          ))}
        </div>

        {rightTab === 'runbook' && (
          <RunbookViewer classified={classified} selectedIdx={selectedIdx} runbooks={runbooks} />
        )}
        {rightTab === 'comms' && (
          <CommTemplatePanel templates={commTemplates} />
        )}
      </div>
    </div>
  )
}
