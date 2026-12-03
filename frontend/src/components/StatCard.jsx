export default function StatCard({ title, value, subtitle, icon = '◉' }) {
  return <article className="metric"><div className="metric-top"><span>{title}</span>
    <span className="metric-icon">{icon}</span></div><strong>{value ?? '—'}</strong>
    <small>{subtitle}</small></article>;
}
