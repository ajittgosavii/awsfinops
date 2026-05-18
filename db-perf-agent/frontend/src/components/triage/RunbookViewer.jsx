import { useState } from 'react'

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false)
  const copy = () => {
    navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  return (
    <button onClick={copy}
      className="text-xs px-2 py-1 rounded bg-slate-700 hover:bg-slate-600 text-slate-300 transition-colors font-mono">
      {copied ? '✓ Copied' : 'Copy SQL'}
    </button>
  )
}

export default function RunbookViewer({ classified, selectedIdx, runbooks }) {
  const [openSteps, setOpenSteps] = useState({})

  if (!classified?.length || selectedIdx === null) {
    return (
      <div className="card p-10 text-center">
        <div className="text-4xl mb-3">📋</div>
        <p className="text-slate-400">Select a query from the table to view its runbook</p>
      </div>
    )
  }

  const cq = classified[selectedIdx]
  if (!cq) return null

  const rc = cq.root_cause
  const steps = runbooks?.[rc] || []
  const q = cq.query

  const toggleStep = (i) => setOpenSteps(prev => ({ ...prev, [i]: !prev[i] }))

  return (
    <div className="space-y-4 animate-fade-in">
      {/* Query header */}
      <div className="card p-5">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div>
            <p className="text-xs text-slate-500 mb-1">SQL ID: <span className="font-mono text-cyan-400">{q.sql_id}</span> • Rank #{q.rank}</p>
            <p className="text-sm text-slate-300 leading-relaxed">{cq.summary}</p>
          </div>
        </div>
        <div className="bg-[#0d1525] rounded-lg p-3 font-mono text-xs text-green-300 overflow-x-auto whitespace-pre-wrap">
          {q.sql_text}
        </div>

        {/* Immediate actions */}
        <div className="mt-4">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">⚡ Immediate Actions</p>
          <ul className="space-y-1.5">
            {cq.immediate_actions?.map((a, i) => (
              <li key={i} className="flex items-start gap-2 text-sm text-slate-300">
                <span className="text-cyan-500 mt-0.5 shrink-0">▸</span>
                {a}
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* Runbook steps */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-700/40">
          <h3 className="font-semibold text-white">
            Diagnostic Runbook — <span className="text-cyan-400">{rc?.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())}</span>
          </h3>
          <p className="text-xs text-slate-500 mt-1">{steps.length} steps • click to expand</p>
        </div>

        {steps.length === 0 ? (
          <p className="p-5 text-slate-500 text-sm">No runbook steps available for this root cause.</p>
        ) : (
          <div className="divide-y divide-slate-700/20">
            {steps.map((step, i) => (
              <div key={i}>
                <button onClick={() => toggleStep(i)}
                  className="w-full px-5 py-4 text-left flex items-center gap-3 hover:bg-slate-700/20 transition-colors">
                  <span className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${openSteps[i] ? 'bg-cyan-500 text-white' : 'bg-slate-700 text-slate-300'}`}>
                    {step.step_num}
                  </span>
                  <span className={`font-semibold text-sm ${openSteps[i] ? 'text-cyan-300' : 'text-white'}`}>{step.title}</span>
                  <span className="ml-auto text-slate-500 text-xs">{openSteps[i] ? '▲' : '▼'}</span>
                </button>
                {openSteps[i] && (
                  <div className="px-5 pb-5 space-y-3 animate-fade-in">
                    <p className="text-sm text-slate-300 leading-relaxed">{step.description}</p>
                    {step.diagnostic_sql && (
                      <div>
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-xs text-slate-500 font-semibold uppercase">Diagnostic SQL</span>
                          <CopyButton text={step.diagnostic_sql} />
                        </div>
                        <div className="sql-block">{step.diagnostic_sql}</div>
                      </div>
                    )}
                    {step.expected_output && (
                      <div className="bg-slate-800/50 border border-slate-700/30 rounded-lg p-3">
                        <p className="text-xs text-slate-500 font-semibold mb-1">Expected Output</p>
                        <p className="text-xs text-slate-300">{step.expected_output}</p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
