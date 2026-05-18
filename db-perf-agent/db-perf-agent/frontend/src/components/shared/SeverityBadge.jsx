export default function SeverityBadge({ severity, size = 'sm' }) {
  const cfg = {
    CRITICAL: 'bg-red-500/20 text-red-400 border-red-500/40',
    HIGH:     'bg-orange-500/20 text-orange-400 border-orange-500/40',
    MEDIUM:   'bg-yellow-500/20 text-yellow-400 border-yellow-500/40',
    LOW:      'bg-green-500/20 text-green-400 border-green-500/40',
  }
  const px = size === 'lg' ? 'px-3 py-1 text-sm' : 'px-2 py-0.5 text-xs'
  const cls = cfg[severity] || 'bg-slate-500/20 text-slate-400 border-slate-500/40'
  return (
    <span className={`inline-flex items-center font-mono font-semibold border rounded-full ${px} ${cls}`}>
      {severity}
    </span>
  )
}
