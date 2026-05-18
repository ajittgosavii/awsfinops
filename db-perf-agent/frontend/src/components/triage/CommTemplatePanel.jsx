import { useState } from 'react'

const TEMPLATE_LABELS = {
  incident_notification:  { label: '🚨 Incident', desc: 'Notify stakeholders of the performance incident' },
  dba_escalation:         { label: '🔧 DBA Escalation', desc: 'Escalate to the DBA team with technical details' },
  developer_fix_request:  { label: '👨‍💻 Dev Request', desc: 'Request query optimization from the dev team' },
  post_incident_summary:  { label: '📝 Post-Incident', desc: 'RCA summary after the incident is resolved' },
}

function CopyText({ text, label }) {
  const [copied, setCopied] = useState(false)
  const copy = () => {
    navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <button onClick={copy}
      className="text-xs px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 text-slate-300 transition-colors">
      {copied ? '✓ Copied!' : label || 'Copy'}
    </button>
  )
}

export default function CommTemplatePanel({ templates }) {
  const [activeType, setActiveType] = useState('incident_notification')
  const [editedBodies, setEditedBodies] = useState({})

  if (!templates?.length) {
    return (
      <div className="card p-10 text-center">
        <div className="text-4xl mb-3">📧</div>
        <p className="text-slate-400">Communication templates will appear after analysis</p>
      </div>
    )
  }

  const templateMap = Object.fromEntries(templates.map(t => [t.template_type, t]))
  const current = templateMap[activeType]
  const body = editedBodies[activeType] ?? current?.body ?? ''

  const download = () => {
    const blob = new Blob([`Subject: ${current.subject}\n\n${body}`], { type: 'text/plain' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${activeType}.txt`
    a.click()
  }

  return (
    <div className="space-y-4 animate-fade-in">
      {/* Template type selector */}
      <div className="grid grid-cols-2 gap-2">
        {Object.entries(TEMPLATE_LABELS).map(([type, meta]) => {
          const has = !!templateMap[type]
          return (
            <button key={type} onClick={() => has && setActiveType(type)} disabled={!has}
              className={`p-3 rounded-xl border text-left transition-all ${activeType === type ? 'border-cyan-500 bg-cyan-500/10' : has ? 'border-slate-700/50 hover:border-cyan-600/40 bg-[#0d1525]' : 'border-slate-700/20 opacity-40 cursor-default bg-[#080d1a]'}`}>
              <p className="text-sm font-semibold text-white">{meta.label}</p>
              <p className="text-xs text-slate-400 mt-0.5">{meta.desc}</p>
            </button>
          )
        })}
      </div>

      {/* Editor */}
      {current && (
        <div className="card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="font-semibold text-white text-sm">{TEMPLATE_LABELS[activeType]?.label}</h4>
            <div className="flex items-center gap-2">
              <CopyText text={`Subject: ${current.subject}\n\n${body}`} label="Copy All" />
              <button onClick={download} className="text-xs px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 text-slate-300 transition-colors">
                ↓ Download
              </button>
            </div>
          </div>

          {/* Subject */}
          <div>
            <label className="text-xs text-slate-500 font-semibold block mb-1.5">Subject Line</label>
            <input type="text" readOnly value={current.subject}
              className="input-field w-full text-sm" />
          </div>

          {/* Body */}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="text-xs text-slate-500 font-semibold">Message Body</label>
              <CopyText text={body} label="Copy Body" />
            </div>
            <textarea
              value={body}
              onChange={e => setEditedBodies(prev => ({ ...prev, [activeType]: e.target.value }))}
              rows={18}
              className="input-field w-full font-mono text-xs resize-none leading-relaxed"
            />
          </div>

          {editedBodies[activeType] !== undefined && (
            <button onClick={() => setEditedBodies(prev => { const n = {...prev}; delete n[activeType]; return n })}
              className="text-xs text-slate-500 hover:text-slate-300 transition-colors">
              ↩ Reset to original
            </button>
          )}
        </div>
      )}
    </div>
  )
}
