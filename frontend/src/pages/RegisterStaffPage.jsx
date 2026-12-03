import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import CredentialsNotice from '../components/CredentialsNotice';
import { DepartmentSelect, TextInput } from '../components/FormFields';
import Navbar from '../components/Navbar';

const blankStaff = { username: '', email: '', password: '', department: 'MCA' };

export default function RegisterStaffPage() {
  const [staff, setStaff] = useState(blankStaff);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const noticeRef = useRef(null);
  const update = (field, value) => setStaff((current) => ({ ...current, [field]: value }));

  async function submit(event) {
    event.preventDefault(); setError(''); setMessage(''); setBusy(true);
    try {
      const response = await api.post('/admin/users', { ...staff, role: 'staff' });
      noticeRef.current?.show({ role: 'Staff', username: response.data.username, password: staff.password });
      setStaff(blankStaff); setMessage('Staff account created.');
    } catch (failure) {
      const detail = failure.response?.data?.detail;
      setError(Array.isArray(detail) ? detail.map((item) => item.msg).join('; ') : detail || 'Staff account could not be created.');
    }
    finally { setBusy(false); }
  }

  return <><Navbar /><main><div className="page-title"><div><p className="eyebrow">ACCOUNT MANAGEMENT</p><h1>Register staff</h1><p className="muted">Create a staff account for university analytics.</p></div></div>
    <CredentialsNotice ref={noticeRef} />{error && <p className="error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    <section className="panel registration-panel"><form className="registration-form" onSubmit={submit}>
      <TextInput label="Username" value={staff.username} onChange={(value) => update('username', value)} minLength="2" maxLength="80" />
      <TextInput label="Email" type="email" value={staff.email} onChange={(value) => update('email', value)} />
      <TextInput label="Password" type="password" value={staff.password} onChange={(value) => update('password', value)} minLength="8" />
      <DepartmentSelect value={staff.department} onChange={(value) => update('department', value)} />
      <button className="primary full-width" disabled={busy}>{busy ? 'Creating…' : 'Register staff'}</button>
    </form><Link className="back-link" to="/admin">Back to dashboard</Link></section>
  </main></>;
}
