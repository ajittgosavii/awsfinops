import SeverityBadge from '../shared/SeverityBadge'

const NODES = ['parser', 'classifier', 'runbook']
const NODE_LABELS = { parser: '📄 Parser', classifier: '🤖 Classifier', runbook: '📋 Runbook' }
const NODE_DESC = {
  parser: 'Detecting format & extracting queries',
  classifier: 'Classifying root causes with AI',
  runbook: 'Generating diagnostic runbooks',
}

const ROOT_CAUSE_COLORS = {
  missing_index: 'text-red-400',
  lock_contention: 'text-orange-400',
  bad_join_order: 'text-yellow-400',
  stale_statistics: 'text-blue-400',
  parameter_sniffing: 'text-purple-400',
  missing_bind_variables: 'text-pink-400',
  temp_space_pressure: 'text-cyan-400',
  io_bound: 'text-green-400',
}

function NodeBubble({ node, activeNode, completedNodes }) {
  const done = completedNodes.includes(node)
  const active = activeNode === node
  return (
    <div className="flex flex-col items-center gap-2 flex-1">
      <div className={`w-12 h-12 rounded-full flex items-center justify-center text-xl border-2 transition-all
        ${done ? 'border-green-500 bg-green-500/20' : active ? 'border-cyan-500 bg-cyan-500/20 animate-pulse' : 'border-slate-600 bg-slate-800/50'}`}>
        {done ? '✓' : NODE_LABELS[node].split(' ')[0]}
      </div>
      <div className="text-center">
        <p className={`text-xs font-semibold ${done ? 'text-green-400' : active ? 'text-cyan-400' : 'text-slate-500'}`}>
          {NODE_LABELS[node].split(' ').slice(1).join(' ')}
        </p>
        <p className="text-xs text-slate-600 mt-0.5">{NODE_DESC[node]}</p>
      </div>
    </div>
  )
}

export default function StreamingProgress({ events }) {
  const activeNode = events.findLast?.(e => e.type === 'node_start')?.node
    || [...events].reverse().find(e => e.type === 'node_start')?.node
  const completedNodes = events.filter(e => e.type === 'node_done').map(e => e.node)
  const classifiedEvents = events.filter(e => e.type === 'query_classified')
  const isComplete = events.some(e => e.type === 'completed')

  const overallSeverity = events.find(e => e.type === 'node_done' && e.node === 'classifier')?.overall_severity

  return (
    <div className="max-w-2xl mx-auto space-y-6 animate-fade-in">
      {/* Node pipeline tracker */}
      <div className="card p-6">
        <h3 className="text-sm font-semibold text-slate-400 mb-5 uppercase tracking-wider">Analysis Pipeline</h3>
        <div className="flex items-start gap-2">
          {NODES.map((node, i) => (
            <div key={node} className="flex items-center flex-1">
              <NodeBubble node={node} activeNode={activeNode} completedNodes={completedNodes} />
              {i < NODES.length - 1 && (
                <div className={`w-8 h-0.5 mx-1 mt-[-20px] transition-colors ${completedNodes.includes(node) ? 'bg-green-500/50' : 'bg-slate-700'}`} />
              )}
            </div>
          ))}
        </div>

        {isComplete && (
          <div className="mt-5 flex items-center justify-between bg-green-500/10 border border-green-500/30 rounded-xl p-3">
            <span className="text-green-400 font-semibold text-sm">✓ Analysis complete</span>
            {overallSeverity && <SeverityBadge severity={overallSeverity} size="lg" />}
          </div>
        )}
      </div>

      {/* Live classified queries feed */}
      {classifiedEvents.length > 0 && (
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-slate-400 mb-4 uppercase tracking-wider">
            Queries Classified <span className="text-cyan-400">{classifiedEvents.length}</span>
          </h3>
          <div className="space-y-2">
            {classifiedEvents.map((e, i) => (
              <div key={i} className="flex items-center gap-3 py-2 px-3 bg-[#0d1525] rounded-lg animate-slide-up">
                <span className="text-slate-500 text-xs font-mono w-6">#{e.rank}</span>
                <span className="font-mono text-xs text-slate-300 w-24 truncate">{e.sql_id}</span>
                <span className={`text-xs font-semibold flex-1 ${ROOT_CAUSE_COLORS[e.root_cause] || 'text-slate-400'}`}>
                  {e.root_cause?.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())}
                </span>
                <SeverityBadge severity={e.severity} />
                <span className="text-xs text-slate-500 w-12 text-right">{Math.round(e.confidence * 100)}%</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Event log */}
      <div className="card p-5">
        <h3 className="text-sm font-semibold text-slate-400 mb-3 uppercase tracking-wider">Live Events</h3>
        <div className="space-y-1.5 max-h-48 overflow-y-auto">
          {events.filter(e => !['query_classified', 'result'].includes(e.type)).map((e, i) => (
            <div key={i} className="flex items-center gap-2 text-xs">
              <span className={`w-2 h-2 rounded-full shrink-0 ${
                e.type === 'error' ? 'bg-red-500' :
                e.type === 'completed' ? 'bg-green-500' :
                e.type === 'node_done' ? 'bg-cyan-500' :
                'bg-slate-600 animate-pulse-dot'
              }`} />
              <span className="text-slate-500 font-mono w-24 shrink-0">{e.type}</span>
              <span className="text-slate-300 truncate">
                {e.message || e.node || (e.overall_severity ? `Overall: ${e.overall_severity}` : '') || (e.session_id ? `Session: ${e.session_id}` : '')}
              </span>
            </div>
          ))}
          {!isComplete && (
            <div className="flex items-center gap-2 text-xs">
              <span className="w-2 h-2 rounded-full bg-cyan-500 animate-pulse-dot" />
              <span className="text-cyan-400">Processing…</span>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
