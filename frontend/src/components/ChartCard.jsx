export default function ChartCard({ title, note, children }) {
  return <section className="panel chart-card"><div className="section-head"><h3>{title}</h3>
    {note && <span className="noisy">{note}</span>}</div>{children}</section>;
}
