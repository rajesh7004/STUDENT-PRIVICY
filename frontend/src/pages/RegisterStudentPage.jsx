import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import CredentialsNotice from '../components/CredentialsNotice';
import { DepartmentSelect, SelectInput, TextInput } from '../components/FormFields';
import Navbar from '../components/Navbar';

const blankStudent = { usn: '', name: '', email: '', phone: '', gender: 'Female', age: 18,
  department: 'MCA', semester: 1, pincode: '', cgpa: 0, username: '', password: '' };

export default function RegisterStudentPage() {
  const [student, setStudent] = useState(blankStudent);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const noticeRef = useRef(null);
  const update = (field, value) => setStudent((current) => ({ ...current, [field]: value }));

  async function submit(event) {
    event.preventDefault(); setError(''); setMessage(''); setBusy(true);
    try {
      const response = await api.post('/admin/students', student);
      noticeRef.current?.show({ role: 'Student', username: response.data.account.username, password: student.password,
        usn: response.data.student.usn, department: response.data.student.department });
      setStudent(blankStudent); setMessage('Student profile and portal login created.');
    } catch (failure) {
      const detail = failure.response?.data?.detail;
      setError(Array.isArray(detail) ? detail.map((item) => item.msg).join('; ') : detail || 'Student profile could not be created.');
    }
    finally { setBusy(false); }
  }

  return <><Navbar /><main><div className="page-title"><div><p className="eyebrow">ACCOUNT MANAGEMENT</p><h1>Register student</h1><p className="muted">Create a student profile and portal login.</p></div></div>
    <CredentialsNotice ref={noticeRef} />{error && <p className="error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    <section className="panel registration-panel"><form className="registration-form" onSubmit={submit}>
      <TextInput label="Student name" value={student.name} onChange={(value) => update('name', value)} minLength="2" />
      <TextInput label="USN" value={student.usn} onChange={(value) => update('usn', value)} minLength="3" />
      <TextInput label="Email" type="email" value={student.email} onChange={(value) => update('email', value)} />
      <TextInput label="Phone" value={student.phone} onChange={(value) => update('phone', value)} minLength="7" />
      <SelectInput label="Gender" value={student.gender} onChange={(value) => update('gender', value)} options={['Female', 'Male', 'Other']} />
      <TextInput label="Age" type="number" min="16" max="100" value={student.age} onChange={(value) => update('age', Number(value))} />
      <DepartmentSelect value={student.department} onChange={(value) => update('department', value)} />
      <SelectInput label="Semester" value={student.semester} onChange={(value) => update('semester', Number(value))} options={[1, 2, 3, 4, 5, 6]} />
      <TextInput label="Pincode" value={student.pincode} onChange={(value) => update('pincode', value)} minLength="3" />
      <TextInput label="Starting CGPA" type="number" min="0" max="10" step="0.01" value={student.cgpa} onChange={(value) => update('cgpa', Number(value))} />
      <TextInput label="Portal username" value={student.username} onChange={(value) => update('username', value)} minLength="2" />
      <TextInput label="Portal password" type="password" value={student.password} onChange={(value) => update('password', value)} minLength="8" />
      <button className="primary full-width" disabled={busy}>{busy ? 'Creating…' : 'Create student and login'}</button>
    </form><Link className="back-link" to="/admin">Back to dashboard</Link></section>
  </main></>;
}
