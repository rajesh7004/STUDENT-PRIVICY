import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import CredentialsNotice from './CredentialsNotice';

const PAGE_SIZE = 50;
const DEPARTMENTS = ['MCA', 'MBA', 'CSE', 'ISE'];

function useDebouncedValue(value) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), 300);
    return () => clearTimeout(timer);
  }, [value]);
  return debounced;
}

function FilterSelect({ label, value, onChange, options }) {
  return <label className="directory-filter">{label}<select value={value} onChange={(event) => onChange(event.target.value)}>
    <option value="">All</option>{options.map((option) => <option key={option} value={option}>{option}</option>)}
  </select></label>;
}

function Pagination({ skip, total, rows, setSkip }) {
  return <div className="directory-pagination"><span className="muted">{total} results</span><div>
    <button className="secondary-button" disabled={skip === 0} onClick={() => setSkip(Math.max(0, skip - PAGE_SIZE))}>Previous</button>
    <button className="secondary-button" disabled={skip + rows.length >= total} onClick={() => setSkip(skip + PAGE_SIZE)}>Next</button>
  </div></div>;
}

function SortableTable({ columns, rows, sort, setSort, actions }) {
  const sorted = [...rows].sort((left, right) => {
    if (!sort.key) return 0;
    const a = left[sort.key] ?? '';
    const b = right[sort.key] ?? '';
    const compare = typeof a === 'number' && typeof b === 'number'
      ? a - b : String(a).localeCompare(String(b), undefined, { sensitivity: 'base' });
    return sort.direction === 'asc' ? compare : -compare;
  });
  function toggleSort(key) {
    setSort((current) => ({ key, direction: current.key === key && current.direction === 'asc' ? 'desc' : 'asc' }));
  }
  return <div className="table-scroll"><table><thead><tr>{columns.map((column) => <th key={column.key}>
    {column.sortable ? <button className="sort-button" onClick={() => toggleSort(column.key)}>{column.label}{sort.key === column.key ? sort.direction === 'asc' ? ' ↑' : ' ↓' : ''}</button> : column.label}
  </th>)}{actions && <th>Actions</th>}</tr></thead><tbody>
    {sorted.map((row) => <tr key={row.id}>{columns.map((column) => <td key={column.key}>{column.render ? column.render(row) : row[column.key] ?? '—'}</td>)}
      {actions && <td className="directory-actions">{actions(row)}</td>}</tr>)}
    {!rows.length && <tr><td colSpan={columns.length + (actions ? 1 : 0)} className="muted">No matching records.</td></tr>}
  </tbody></table></div>;
}

export default function AccountManager({ onRefresh, edit }) {
  const [staffLogins, setStaffLogins] = useState([]);
  const [studentLogins, setStudentLogins] = useState([]);
  const [students, setStudents] = useState([]);
  const [staffTotal, setStaffTotal] = useState(0);
  const [studentLoginTotal, setStudentLoginTotal] = useState(0);
  const [studentTotal, setStudentTotal] = useState(0);
  const [staffFilters, setStaffFilters] = useState({ q: '', department: '', status: '' });
  const [studentLoginFilters, setStudentLoginFilters] = useState({ q: '', department: '', status: '' });
  const [studentFilters, setStudentFilters] = useState({ q: '', department: '', semester: '', gender: '', min_cgpa: '', max_cgpa: '' });
  const staffSearch = useDebouncedValue(staffFilters.q);
  const studentLoginSearch = useDebouncedValue(studentLoginFilters.q);
  const studentDetailsSearch = useDebouncedValue(studentFilters.q);
  const [staffSkip, setStaffSkip] = useState(0);
  const [studentLoginSkip, setStudentLoginSkip] = useState(0);
  const [studentSkip, setStudentSkip] = useState(0);
  const [staffSort, setStaffSort] = useState({ key: '', direction: 'asc' });
  const [studentLoginSort, setStudentLoginSort] = useState({ key: '', direction: 'asc' });
  const [studentSort, setStudentSort] = useState({ key: '', direction: 'asc' });
  const [directoryError, setDirectoryError] = useState('');
  const [notice, setNotice] = useState('');
  const [pendingDelete, setPendingDelete] = useState(null);
  const [confirmation, setConfirmation] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [resettingId, setResettingId] = useState(null);
  const [resetAccount, setResetAccount] = useState(null);
  const [resetPassword, setResetPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showResetPassword, setShowResetPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const credentialsNoticeRef = useRef(null);

  async function loadStaffLogins() {
    try {
      const params = { skip: staffSkip, limit: PAGE_SIZE };
      if (staffSearch.trim()) params.q = staffSearch.trim();
      if (staffFilters.department) params.department = staffFilters.department;
      if (staffFilters.status) params.is_active = staffFilters.status === 'active';
      const response = await api.get('/admin/staff-logins', { params });
      setStaffLogins(response.data);
      setStaffTotal(Number(response.headers['x-total-count'] || 0));
      setDirectoryError('');
    } catch (failure) { setDirectoryError(failure.response?.data?.detail || 'Account directory could not be loaded.'); }
  }

  async function loadStudentLogins() {
    try {
      const params = { skip: studentLoginSkip, limit: PAGE_SIZE };
      if (studentLoginSearch.trim()) params.q = studentLoginSearch.trim();
      if (studentLoginFilters.department) params.department = studentLoginFilters.department;
      if (studentLoginFilters.status) params.is_active = studentLoginFilters.status === 'active';
      const response = await api.get('/admin/student-logins', { params });
      setStudentLogins(response.data);
      setStudentLoginTotal(Number(response.headers['x-total-count'] || 0));
      setDirectoryError('');
    } catch (failure) { setDirectoryError(failure.response?.data?.detail || 'Student logins could not be loaded.'); }
  }

  async function loadStudents() {
    try {
      const params = { skip: studentSkip, limit: PAGE_SIZE };
      if (studentDetailsSearch.trim()) params.q = studentDetailsSearch.trim();
      for (const field of ['department', 'semester', 'gender', 'min_cgpa', 'max_cgpa']) {
        if (studentFilters[field] !== '') params[field] = studentFilters[field];
      }
      const response = await api.get('/admin/students', { params });
      setStudents(response.data);
      setStudentTotal(Number(response.headers['x-total-count'] || 0));
      setDirectoryError('');
    } catch (failure) { setDirectoryError(failure.response?.data?.detail || 'Student details could not be loaded.'); }
  }

  useEffect(() => { loadStaffLogins(); }, [staffSearch, staffFilters.department, staffFilters.status, staffSkip]);
  useEffect(() => { loadStudentLogins(); }, [studentLoginSearch, studentLoginFilters.department,
    studentLoginFilters.status, studentLoginSkip]);
  useEffect(() => { loadStudents(); }, [studentDetailsSearch, studentFilters.department, studentFilters.semester,
    studentFilters.gender, studentFilters.min_cgpa, studentFilters.max_cgpa, studentSkip]);

  function updateStaffFilter(field, value) {
    setStaffFilters((current) => ({ ...current, [field]: value }));
    setStaffSkip(0);
  }

  function updateStudentLoginFilter(field, value) {
    setStudentLoginFilters((current) => ({ ...current, [field]: value }));
    setStudentLoginSkip(0);
  }

  function updateStudentFilter(field, value) {
    setStudentFilters((current) => ({ ...current, [field]: value }));
    setStudentSkip(0);
  }

  function clearStaffFilters() {
    setStaffFilters({ q: '', department: '', status: '' }); setStaffSkip(0);
  }

  function clearStudentLoginFilters() {
    setStudentLoginFilters({ q: '', department: '', status: '' }); setStudentLoginSkip(0);
  }

  function clearStudentFilters() {
    setStudentFilters({ q: '', department: '', semester: '', gender: '', min_cgpa: '', max_cgpa: '' }); setStudentSkip(0);
  }

  async function toggle(account) {
    try {
      await api.patch(`/admin/users/${account.id}`, { is_active: !account.is_active });
      await Promise.all([account.role === 'staff' ? loadStaffLogins() : loadStudentLogins(), onRefresh()]);
    } catch (failure) { setDirectoryError(failure.response?.data?.detail || 'Account status could not be changed.'); }
  }

  async function editAccount(account) {
    await edit(account);
    await (account.role === 'staff' ? loadStaffLogins() : loadStudentLogins());
  }

  async function copyUsername(account) {
    try {
      await navigator.clipboard.writeText(account.username);
      setNotice('Username copied.');
    } catch { setDirectoryError('Username could not be copied.'); }
  }

  async function openPasswordReset(account) {
    setDirectoryError(''); setResetAccount(account); setResetPassword(''); setConfirmPassword('');
  }

  async function submitPasswordReset() {
    if (!resetAccount || !resetPasswordValid || resetPassword !== confirmPassword) return;
    setDirectoryError(''); setResettingId(resetAccount.id);
    try {
      const response = await api.post(`/admin/users/${resetAccount.id}/reset-password`, { new_password: resetPassword, confirm_password: confirmPassword });
      credentialsNoticeRef.current?.show({ title: 'Password updated', role: resetAccount.role === 'staff' ? 'Staff' : 'Student',
        username: response.data.username, password: resetPassword, usn: resetAccount.usn, department: resetAccount.department });
      setNotice(`Password updated for ${resetAccount.username}.`);
      setResetAccount(null); setResetPassword(''); setConfirmPassword('');
    } catch (failure) { setDirectoryError(failure.response?.data?.detail || 'Password reset could not be completed.'); }
    finally { setResettingId(null); }
  }

  const resetPasswordValid = resetPassword.length >= 8 && /[A-Za-z]/.test(resetPassword) && /[0-9]/.test(resetPassword)
    && ![resetAccount?.username, resetAccount?.usn].filter(Boolean).some((value) => resetPassword.toLowerCase() === value.toLowerCase());

  function askDelete(type, row) {
    setPendingDelete({ type, row }); setConfirmation(''); setDirectoryError('');
  }

  function expectedConfirmation() {
    if (!pendingDelete) return '';
    if (pendingDelete.type === 'student') return pendingDelete.row.usn;
    if (pendingDelete.row.role === 'student') return pendingDelete.row.usn || pendingDelete.row.username;
    return pendingDelete.row.username;
  }

  async function confirmDelete() {
    if (!pendingDelete || confirmation !== expectedConfirmation()) return;
    setDeleting(true); setDirectoryError('');
    const { type, row } = pendingDelete;
    try {
      if (type === 'student') await api.delete(`/admin/students/${row.id}`);
      else if (row.role === 'student') await api.delete(`/admin/students/${row.student_id}`);
      else await api.delete(`/admin/users/${row.id}/permanent`);
      setPendingDelete(null); setConfirmation(''); setNotice(`${type === 'student' || row.role === 'student' ? 'Student' : 'Account'} permanently deleted.`);
      await Promise.all([loadStaffLogins(), loadStudentLogins(), loadStudents(), onRefresh()]);
    } catch (failure) { setDirectoryError(failure.response?.data?.detail || 'The record could not be deleted.'); }
    finally { setDeleting(false); }
  }

  const staffColumns = [
    { key: 'username', label: 'Username', sortable: true },
    { key: 'department', label: 'Department', sortable: true },
    { key: 'is_active', label: 'Status', render: (row) => row.is_active ? 'Active' : 'Inactive' },
  ];
  const studentLoginColumns = [
    { key: 'username', label: 'Username', sortable: true }, { key: 'name', label: 'Name', sortable: true },
    { key: 'usn', label: 'USN' }, { key: 'department', label: 'Department', sortable: true },
    { key: 'is_active', label: 'Status', render: (row) => row.is_active ? 'Active' : 'Inactive' },
  ];
  const studentColumns = [
    { key: 'usn', label: 'USN' }, { key: 'name', label: 'Name', sortable: true },
    { key: 'department', label: 'Department', sortable: true }, { key: 'semester', label: 'Semester' },
    { key: 'cgpa', label: 'CGPA', sortable: true }, { key: 'email', label: 'Email' }, { key: 'phone', label: 'Phone' },
  ];
  const studentAccount = pendingDelete?.type === 'account' && pendingDelete.row.role === 'student';

  return <section className="panel"><div className="section-head"><div><h3>Account management</h3>
    <p className="muted">Register new staff or student access, or manage existing accounts.</p></div></div>
    <div className="registration-cards">
      <Link className="registration-card" to="/admin/register-staff"><strong>Register staff</strong><span>Create a staff account</span></Link>
      <Link className="registration-card" to="/admin/register-student"><strong>Register student</strong><span>Create a profile and portal login</span></Link>
    </div>
    <CredentialsNotice ref={credentialsNoticeRef} />
    {notice && <p className="success-message" role="status">{notice}<button onClick={() => setNotice('')}>Dismiss</button></p>}
    {directoryError && <p className="error" role="alert">{directoryError}<button onClick={() => setDirectoryError('')}>Dismiss</button></p>}
    {resetAccount && <section className="panel" aria-label="Set account password">
      <h3>Set password for {resetAccount.username}</h3>
      <label className="form-field">New password<input type={showResetPassword ? 'text' : 'password'} value={resetPassword} onChange={(event) => setResetPassword(event.target.value)} /></label>
      {resetPassword && !resetPasswordValid && <p className="error">Use at least 8 characters, including a letter and a digit, and do not use the username or USN.</p>}
      <button type="button" onClick={() => setShowResetPassword((value) => !value)}>{showResetPassword ? 'Hide' : 'Show'}</button>
      <label className="form-field">Confirm password<input type={showConfirmPassword ? 'text' : 'password'} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label>
      {confirmPassword && confirmPassword !== resetPassword && <p className="error">Passwords do not match.</p>}
      <button type="button" disabled={!resetPasswordValid || confirmPassword !== resetPassword || resettingId === resetAccount.id} onClick={submitPasswordReset}>Set password</button>
      <button type="button" onClick={() => { setResetAccount(null); setResetPassword(''); setConfirmPassword(''); }}>Cancel</button>
    </section>}
    <div className="section-head account-table-heading"><h3>Staff logins</h3></div>
    <div className="directory-filters">
      <label className="directory-filter search-filter">Search staff<input value={staffFilters.q} onChange={(event) => updateStaffFilter('q', event.target.value)} placeholder="Username" /></label>
      <FilterSelect label="Department" value={staffFilters.department} onChange={(value) => updateStaffFilter('department', value)} options={DEPARTMENTS} />
      <FilterSelect label="Status" value={staffFilters.status} onChange={(value) => updateStaffFilter('status', value)} options={['active', 'inactive']} />
      <button className="secondary-button" onClick={clearStaffFilters}>Clear filters</button>
    </div>
    <SortableTable columns={staffColumns} rows={staffLogins} sort={staffSort} setSort={setStaffSort} actions={(row) => <>
      <button className="table-action" onClick={() => copyUsername(row)}>Copy username</button>
      <button className="table-action" onClick={() => openPasswordReset(row)} disabled={resettingId === row.id}>{resettingId === row.id ? 'Resetting…' : 'Reset password'}</button>
      <button className="table-action" onClick={() => editAccount(row)}>Edit</button>
      <button className="table-action" onClick={() => toggle(row)}>{row.is_active ? 'Deactivate' : 'Activate'}</button>
      <button className="delete-action" onClick={() => askDelete('account', row)}>Delete</button>
    </>} />
    <Pagination skip={staffSkip} total={staffTotal} rows={staffLogins} setSkip={setStaffSkip} />

    <div className="section-head account-table-heading"><h3>Student logins</h3></div>
    <div className="directory-filters">
      <label className="directory-filter search-filter">Search student logins<input value={studentLoginFilters.q} onChange={(event) => updateStudentLoginFilter('q', event.target.value)} placeholder="Username, name or USN" /></label>
      <FilterSelect label="Department" value={studentLoginFilters.department} onChange={(value) => updateStudentLoginFilter('department', value)} options={DEPARTMENTS} />
      <FilterSelect label="Status" value={studentLoginFilters.status} onChange={(value) => updateStudentLoginFilter('status', value)} options={['active', 'inactive']} />
      <button className="secondary-button" onClick={clearStudentLoginFilters}>Clear filters</button>
    </div>
    <SortableTable columns={studentLoginColumns} rows={studentLogins} sort={studentLoginSort} setSort={setStudentLoginSort} actions={(row) => <>
      <button className="table-action" onClick={() => copyUsername(row)}>Copy username</button>
      <button className="table-action" onClick={() => openPasswordReset(row)} disabled={resettingId === row.id}>{resettingId === row.id ? 'Resetting…' : 'Reset password'}</button>
      <button className="table-action" onClick={() => editAccount(row)}>Edit</button>
      <button className="table-action" onClick={() => toggle(row)}>{row.is_active ? 'Deactivate' : 'Activate'}</button>
      <button className="delete-action" onClick={() => askDelete('account', row)}>Delete</button>
    </>} />
    <Pagination skip={studentLoginSkip} total={studentLoginTotal} rows={studentLogins} setSkip={setStudentLoginSkip} />

    <div className="section-head account-table-heading"><div><h3>Student details</h3><p className="muted">Full student records are visible to administrators only.</p></div></div>
    <div className="directory-filters student-directory-filters">
      <label className="directory-filter search-filter">Search students<input value={studentFilters.q} onChange={(event) => updateStudentFilter('q', event.target.value)} placeholder="Name, USN or email" /></label>
      <FilterSelect label="Department" value={studentFilters.department} onChange={(value) => updateStudentFilter('department', value)} options={DEPARTMENTS} />
      <FilterSelect label="Semester" value={studentFilters.semester} onChange={(value) => updateStudentFilter('semester', value)} options={[1, 2, 3, 4, 5, 6, 7, 8]} />
      <FilterSelect label="Gender" value={studentFilters.gender} onChange={(value) => updateStudentFilter('gender', value)} options={['Female', 'Male', 'Other', 'F', 'M']} />
      <label className="directory-filter">Min CGPA<input type="number" min="0" max="10" step="0.01" value={studentFilters.min_cgpa} onChange={(event) => updateStudentFilter('min_cgpa', event.target.value)} /></label>
      <label className="directory-filter">Max CGPA<input type="number" min="0" max="10" step="0.01" value={studentFilters.max_cgpa} onChange={(event) => updateStudentFilter('max_cgpa', event.target.value)} /></label>
      <button className="secondary-button" onClick={clearStudentFilters}>Clear filters</button>
    </div>
    <SortableTable columns={studentColumns} rows={students} sort={studentSort} setSort={setStudentSort} actions={(row) =>
      <button className="delete-action" onClick={() => askDelete('student', row)}>Delete</button>} />
    <Pagination skip={studentSkip} total={studentTotal} rows={students} setSkip={setStudentSkip} />

    {pendingDelete && <div className="confirm-backdrop"><section className="confirm-modal" role="dialog" aria-modal="true" aria-labelledby="delete-title">
      <h3 id="delete-title">Permanently delete {pendingDelete.type === 'student' ? pendingDelete.row.name
        : pendingDelete.row.role === 'student' ? pendingDelete.row.student_name || pendingDelete.row.username : pendingDelete.row.username}?</h3>
      <p>{pendingDelete.type === 'student' || studentAccount
        ? 'This removes their login and academic records and cannot be undone.'
        : 'This permanently removes their login and cannot be undone.'}</p>
      <label className="directory-filter">Type <strong>{expectedConfirmation()}</strong> to confirm
        <input autoFocus value={confirmation} onChange={(event) => setConfirmation(event.target.value)} disabled={deleting} />
      </label>
      <div className="confirm-actions"><button className="secondary-button" onClick={() => { setPendingDelete(null); setConfirmation(''); }} disabled={deleting}>Cancel</button>
        <button className="delete-action" onClick={confirmDelete} disabled={deleting || confirmation !== expectedConfirmation()}>{deleting ? 'Deleting…' : 'Permanently delete'}</button></div>
    </section></div>}
  </section>;
}
