import SeverityBadge from '../shared/SeverityBadge'

const ROOT_CAUSE_STYLES = {
  missing_index:         'bg-red-500/10 text-red-400 border-red-500/30',
  lock_contention:       'bg-orange-500/10 text-orange-400 border-orange-500/30',
  bad_join_order:        'bg-yellow-500/10 text-yellow-400 border-yellow-500/30',
  stale_statistics:      'bg-blue-500/10 text-blue-400 border-blue-500/30',
  parameter_sniffing:    'bg-purple-500/10 text-purple-400 border-purple-500/30',
  missing_bind_variables:'bg-pink-500/10 text-pink-400 border-pink-500/30',
  temp_space_pressure:   'bg-cyan-500/10 text-cyan-400 border-cyan-500/30',
  io_bound:              'bg-green-500/10 text-green-400 border-green-500/30',
}

export default function QueryClassificationTable({ classified, selectedIdx, onSelect }) {
  if (!classified?.length) return null

  return (
    <div className="card overflow-hidden">
      <div className="px-5 py-4 border-b border-slate-700/40 flex items-center justify-between">
        <h3 className="font-semibold text-white">Classified Queries</h3>
        <span className="text-xs text-slate-500">{classified.length} queries • click to inspect runbook</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-700/40">
              {['Rank', 'SQL ID', 'Root Cause', 'Severity', 'Confidence', 'DB Time%', 'Elapsed ms'].map(h => (
                <th key={h} className="px-4 py-3 text-left text-xs text-slate-500 font-semibold uppercase tracking-wide">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {classified.map((cq, i) => {
              const q = cq.query
              const isSelected = i === selectedIdx
              const rcStyle = ROOT_CAUSE_STYLES[cq.root_cause] || 'bg-slate-500/10 text-slate-400 border-slate-500/30'
              return (
                <tr key={i} onClick={() => onSelect(i)}
                  className={`border-b border-slate-700/20 cursor-pointer transition-colors ${isSelected ? 'bg-cyan-500/10' : 'hover:bg-slate-700/20'}`}>
                  <td className="px-4 py-3">
                    <span className="w-6 h-6 rounded-full bg-slate-700 text-xs flex items-center justify-center font-mono text-slate-300">{q.rank}</span>
                  </td>
                  <td className="px-4 py-3">
                    <span className="font-mono text-xs text-cyan-400">{q.sql_id}</span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border ${rcStyle}`}>
                      {cq.root_cause?.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <SeverityBadge severity={cq.severity} />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div className="w-16 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                        <div className="h-full bg-cyan-500 rounded-full" style={{ width: `${Math.round(cq.confidence * 100)}%` }} />
                      </div>
                      <span className="text-xs text-slate-400">{Math.round(cq.confidence * 100)}%</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <span className={`text-sm font-semibold ${q.db_time_pct > 10 ? 'text-red-400' : q.db_time_pct > 5 ? 'text-orange-400' : 'text-slate-300'}`}>
                      {q.db_time_pct?.toFixed(1)}%
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <span className="text-xs font-mono text-slate-300">
                      {q.avg_elapsed_ms?.toFixed(0)}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {/* Summary banner */}
      <div className="px-5 py-3 border-t border-slate-700/40 bg-slate-800/20 flex flex-wrap gap-4 text-xs text-slate-400">
        <span>Total DB Time: <b className="text-white">{classified.reduce((s, c) => s + (c.query?.db_time_pct || 0), 0).toFixed(1)}%</b></span>
        <span>Queries analyzed: <b className="text-white">{classified.length}</b></span>
        <span>Unique root causes: <b className="text-white">{[...new Set(classified.map(c => c.root_cause))].length}</b></span>
      </div>
    </div>
  )
}
