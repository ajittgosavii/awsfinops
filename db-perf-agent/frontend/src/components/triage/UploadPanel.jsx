import { useState, useRef, useEffect } from 'react'
import { authFetch } from '../../lib/authFetch'

const CAUSE_LABELS = {
  rds_pi: '🟢 RDS Performance Insights (JSON)',
  oracle_awr: '🟠 Oracle AWR Report (Text)',
  unknown: '⚪ Unknown — will auto-detect',
}

function detectFormat(content) {
  if (!content) return ''
  const t = content.trim()
  if (t.startsWith('{') || t.startsWith('[')) {
    try { JSON.parse(t); return 'rds_pi' } catch (_) {}
  }
  if (/SQL ordered by|AWR Report|SQL Text|DB Time%/i.test(t)) return 'oracle_awr'
  return 'unknown'
}

export default function UploadPanel({ onAnalyze, loading }) {
  const [tab, setTab] = useState('sample')
  const [content, setContent] = useState('')
  const [filename, setFilename] = useState('')
  const [detected, setDetected] = useState('')
  const [samples, setSamples] = useState([])
  const [selectedSample, setSelectedSample] = useState(null)
  const [dragOver, setDragOver] = useState(false)
  const fileRef = useRef()

  useEffect(() => {
    authFetch('/api/samples/')
      .then(r => r.json())
      .then(d => setSamples(d.samples || []))
      .catch(() => {})
  }, [])

  useEffect(() => {
    setDetected(detectFormat(content))
  }, [content])

  const loadSample = async (s) => {
    setSelectedSample(s.filename)
    const res = await authFetch(`/api/samples/${s.filename}`)
    const d = await res.json()
    setContent(d.content)
    setFilename(s.filename)
    setTab('paste')
  }

  const handleFile = (file) => {
    if (!file) return
    setFilename(file.name)
    const reader = new FileReader()
    reader.onload = (e) => { setContent(e.target.result); setTab('paste') }
    reader.readAsText(file)
  }

  const submit = () => {
    if (content.trim()) onAnalyze(content, filename)
  }

  return (
    <div className="card p-6 max-w-2xl mx-auto">
      <div className="flex items-center gap-3 mb-6">
        <div className="w-10 h-10 rounded-xl bg-cyan-500/20 flex items-center justify-center text-xl">🔍</div>
        <div>
          <h2 className="text-lg font-bold text-white">DB Performance Triage</h2>
          <p className="text-xs text-slate-400">Upload RDS Performance Insights or Oracle AWR data</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-[#0d1525] rounded-lg p-1 mb-5">
        {[['sample', '📋 Samples'], ['file', '📁 File Upload'], ['paste', '📝 Paste']].map(([t, label]) => (
          <button key={t} onClick={() => setTab(t)}
            className={`flex-1 py-1.5 text-sm rounded-md font-medium transition-colors ${tab === t ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'sample' && (
        <div className="space-y-3">
          {samples.length === 0 && <p className="text-slate-500 text-sm text-center py-4">Loading samples…</p>}
          {samples.map(s => (
            <button key={s.filename} onClick={() => loadSample(s)}
              className={`w-full text-left p-4 rounded-xl border transition-all ${selectedSample === s.filename ? 'border-cyan-500 bg-cyan-500/10' : 'border-slate-700/50 bg-[#0d1525] hover:border-cyan-600/50'}`}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-semibold text-white text-sm">{s.name}</p>
                  <p className="text-xs text-slate-400 mt-1">{s.description}</p>
                </div>
                <span className={`shrink-0 px-2 py-0.5 rounded text-xs font-mono border ${s.format === 'rds_pi' ? 'bg-green-500/10 text-green-400 border-green-500/30' : 'bg-orange-500/10 text-orange-400 border-orange-500/30'}`}>
                  {s.format === 'rds_pi' ? 'RDS PI' : 'Oracle AWR'}
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-2">🔧 {s.engine}</p>
            </button>
          ))}
        </div>
      )}

      {tab === 'file' && (
        <div
          onDragOver={e => { e.preventDefault(); setDragOver(true) }}
          onDragLeave={() => setDragOver(false)}
          onDrop={e => { e.preventDefault(); setDragOver(false); handleFile(e.dataTransfer.files[0]) }}
          onClick={() => fileRef.current?.click()}
          className={`border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-colors ${dragOver ? 'border-cyan-500 bg-cyan-500/10' : 'border-slate-600/50 hover:border-cyan-600/50'}`}>
          <input ref={fileRef} type="file" accept=".json,.txt,.html" className="hidden"
            onChange={e => handleFile(e.target.files[0])} />
          <div className="text-4xl mb-3">📂</div>
          <p className="text-white font-medium">Drop file here or click to browse</p>
          <p className="text-slate-400 text-sm mt-1">Supports: RDS Performance Insights (.json), Oracle AWR (.txt, .html)</p>
          {filename && <p className="mt-3 text-cyan-400 text-sm font-mono">✓ {filename}</p>}
        </div>
      )}

      {tab === 'paste' && (
        <div>
          <textarea
            value={content}
            onChange={e => setContent(e.target.value)}
            placeholder="Paste RDS Performance Insights JSON or Oracle AWR text here..."
            rows={12}
            className="input-field w-full font-mono text-xs resize-none"
          />
        </div>
      )}

      {/* Format detector */}
      {content && (
        <div className="mt-3 flex items-center gap-2">
          <span className="text-xs text-slate-500">Detected:</span>
          <span className="text-xs font-medium text-slate-300">{CAUSE_LABELS[detected] || detected}</span>
        </div>
      )}

      {/* Analyze button */}
      <div className="mt-5">
        <button onClick={submit} disabled={!content.trim() || loading}
          className="btn-primary w-full py-3 text-base flex items-center justify-center gap-2">
          {loading ? (
            <>
              <span className="animate-spin inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full" />
              Analyzing...
            </>
          ) : (
            <>⚡ Run AI Triage Analysis</>
          )}
        </button>
        <p className="text-center text-xs text-slate-500 mt-2">
          LangGraph pipeline: Parser → Classifier → Runbook Generator
        </p>
      </div>
    </div>
  )
}
