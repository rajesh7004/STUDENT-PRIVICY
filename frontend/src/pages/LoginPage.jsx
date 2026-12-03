import { useState } from 'react';
import { ArrowLeft, BookOpen, Eye, EyeOff, GraduationCap, LockKeyhole, ShieldCheck, UserCog } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const ROLE_OPTIONS = [
  { key: 'admin', label: 'Admin', description: 'Manage users, datasets, and privacy controls.', username: 'admin', password: 'Admin@123', icon: UserCog },
  { key: 'staff', label: 'Staff', description: 'View privacy-protected department analytics.', username: 'staff_mca', password: 'Staff@123', icon: BookOpen },
  { key: 'student', label: 'Student', description: 'View your own academic progress securely.', username: 'student1', password: 'Student@123', icon: GraduationCap },
];

export default function LoginPage() {
  const [selectedRole, setSelectedRole] = useState(null);
  const [form, setForm] = useState({ username: '', password: '' });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const { login, sessionExpired } = useAuth();
  const navigate = useNavigate();
  const selected = ROLE_OPTIONS.find((option) => option.key === selectedRole);

  function selectRole(option) {
    setSelectedRole(option.key);
    setForm({ username: option.username, password: option.password });
    setError('');
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const role = await login(form);
      navigate(`/${role}`);
    } catch (failure) {
      setError(failure.response?.data?.detail || (failure.request
        ? 'Could not reach the API. Make sure the backend is running.'
        : 'Sign in failed. Please check the entered credentials.'));
    } finally {
      setBusy(false);
    }
  }

  if (selected) {
    return <div className="role-login-wrap"><section className="role-login-panel">
      <button className="back-button" onClick={() => setSelectedRole(null)}><ArrowLeft size={18} /> Choose a different role</button>
      <div className="role-login-title"><span className={`role-icon ${selected.key}`}><selected.icon size={30} /></span>
        <div><p className="eyebrow">{selected.label.toUpperCase()} PORTAL</p><h1>Sign in as {selected.label}</h1><p className="muted">{selected.description}</p></div></div>
      <form className="role-login-form" onSubmit={submit}>
        <label>Username<input value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} required /></label>
        <label>Password<div className="password-field"><input type={showPassword ? 'text' : 'password'} value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} required />
          <button type="button" aria-label="Show or hide password" onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div></label>
        <button className="role-signin" disabled={busy}>{busy ? 'Signing in...' : `Enter ${selected.label} dashboard`}</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {!error && sessionExpired && <p className="error" role="alert">Your session expired or became invalid. Please sign in again.</p>}
      <p className="login-note"><LockKeyhole size={15} /> Your access is protected by role-based permissions.</p>
    </section></div>;
  }

  return <div className="role-picker-wrap"><section className="role-picker">
    <div className="role-picker-header"><div className="university-mark"><ShieldCheck size={26} /></div>
      <p className="eyebrow">PRIVACY PRESERVING UNIVERSITY ANALYSIS</p><h1>Choose your portal</h1>
      <p className="muted">Select the dashboard that matches your university role.</p></div>
    {sessionExpired && <p className="error" role="alert">Your session expired or became invalid. Please sign in again.</p>}
    <div className="role-grid">{ROLE_OPTIONS.map((option) => <button className={`role-card ${option.key}`} key={option.key} onClick={() => selectRole(option)}>
      <span className={`role-icon ${option.key}`}><option.icon size={50} strokeWidth={1.6} /></span><h2>{option.label}</h2><p>{option.description}</p><span className="role-card-link">Continue <span aria-hidden="true">→</span></span>
    </button>)}</div>
    <p className="role-picker-footer"><LockKeyhole size={15} /> Personal data is accessible only to authorized roles.</p>
  </section></div>;
}
