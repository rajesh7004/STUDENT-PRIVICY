import { ShieldCheck } from 'lucide-react';

export default function AdminHeading({ title, subtitle }) {
  return <div className="page-title"><div><p className="eyebrow">ADMINISTRATION</p>
    <h1>{title}</h1><p className="muted">{subtitle}</p></div>
    <span className="secure"><ShieldCheck size={16} /> Secure workspace</span></div>;
}
