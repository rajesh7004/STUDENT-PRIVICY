import { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import api from '../api/client';
import AccountManager from '../components/AccountManager';
import AdminHeading from '../components/AdminHeading';
import ChartCard from '../components/ChartCard';
import DataSection from '../components/DataSection';
import DatasetUpload from '../components/DatasetUpload';
import Navbar from '../components/Navbar';
import StatCard from '../components/StatCard';

export default function AdminPage() {
  const [data, setData] = useState({ overview: {}, logs: [], utility: [], departments: [], raw: [] });
  const [dataset, setDataset] = useState('students');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);

  async function refresh() {
    setLoading(true);
    try {
      const [overview, logs, utility, departments, raw] = await Promise.all([
        api.get('/admin/overview'), api.get('/admin/audit-logs'),
        api.get('/admin/privacy-utility-report'), api.get('/admin/analytics'),
        api.get('/admin/raw/students'),
      ]);
      setData({ overview: overview.data, logs: logs.data,
        utility: utility.data, departments: departments.data, raw: raw.data });
    } catch { setError('Unable to load administration data. Confirm the backend is running.'); }
    finally { setLoading(false); }
  }

  useEffect(() => { refresh(); }, []);

  async function toggleAccount(account) {
    try { await api.patch(`/admin/users/${account.id}`, { is_active: !account.is_active }); await refresh(); }
    catch { setError('Account status could not be changed.'); }
  }

  async function editAccount(account) {
    const email = window.prompt('Update account email', account.email);
    if (!email || email === account.email) return;
    try { await api.patch(`/admin/users/${account.id}`, { email }); await refresh(); }
    catch { setError('Account details could not be updated.'); }
  }

  async function uploadFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    const form = new FormData(); form.append('file', file);
    try { const result = await api.post(`/admin/upload/${dataset}`, form);
      setMessage(`Imported ${result.data.rows} ${dataset} rows.`); await refresh(); }
    catch (failure) { setError(failure.response?.data?.detail || 'CSV upload failed validation.'); }
    finally { event.target.value = ''; }
  }

  return <><Navbar /><main><AdminHeading title="University overview" subtitle="Manage accounts, datasets, and university analytics." />
    {error && <p className="error" role="alert">{error}<button onClick={() => setError('')}>Dismiss</button></p>}
    {message && <p className="success-message">{message}<button onClick={() => setMessage('')}>Dismiss</button></p>}
    {loading && <p className="muted" role="status">Loading university data…</p>}
    <div className="grid four"><StatCard title="Students" value={data.overview.total_students} subtitle="Synthetic or imported profiles" />
      <StatCard title="Active staff" value={data.overview.staff} subtitle="Accounts with access" />
      <StatCard title="Departments" value={data.overview.departments} subtitle="Across the university" />
      <StatCard title="Average CGPA" value={Number(data.overview.average_cgpa || 0).toFixed(2)} subtitle="Institution-wide" /></div>
    <div className="grid two"><ChartCard title="Department outcomes"><ResponsiveContainer width="100%" height={250}>
      <BarChart data={data.departments}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="department" /><YAxis /><Tooltip /><Bar dataKey="pass_pct" name="Pass %" fill="#6487e8" /><Bar dataKey="placement_pct" name="Placement %" fill="#48a98b" /></BarChart>
    </ResponsiveContainer></ChartCard><ChartCard title="Privacy vs utility" note="Admin report">
      <ResponsiveContainer width="100%" height={250}><LineChart data={data.utility}><CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="epsilon" /><YAxis /><Tooltip /><Line dataKey="deviation_pct" name="Error %" stroke="#4f74d9" strokeWidth={3} /></LineChart></ResponsiveContainer>
      <p className="muted tiny">Lower epsilon adds stronger noise.</p></ChartCard></div>
    <DatasetUpload dataset={dataset} setDataset={setDataset} upload={uploadFile} />
    <AccountManager onRefresh={refresh} edit={editAccount} />
    <DataSection title="Raw student data (admin only)" columns={['usn', 'name', 'email', 'department', 'semester', 'cgpa']} rows={data.raw.slice(0, 20)} />
    <DataSection title="Recent audit activity" columns={['timestamp', 'user_id', 'action', 'details']} rows={data.logs.slice(0, 20)} />
  </main></>;
}
