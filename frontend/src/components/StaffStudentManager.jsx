import { useEffect, useMemo, useRef, useState } from 'react';
import { Save, UserRoundPen } from 'lucide-react';
import api from '../api/client';
import DataTable from './DataTable';
import StaffSubjectsPanel from './StaffSubjectsPanel';

export default function StaffStudentManager({ onSummaryChange }) {
  const [students, setStudents] = useState([]);
  const [selected, setSelected] = useState(null);
  const [profile, setProfile] = useState(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [search, setSearch] = useState('');
  const [semester, setSemester] = useState('');
  const editorRef = useRef(null);

  async function loadStudents() {
    try {
      const { data } = await api.get('/staff/students/manage');
      setStudents(data);
    } catch (failure) {
      setError(failure.response?.data?.detail || 'Unable to load your department students.');
    }
  }

  function chooseStudent(student) {
    setError(''); setMessage(''); setSelected(student); setProfile(student);
  }

  useEffect(() => { loadStudents(); }, []);
  useEffect(() => {
    if (selected) editorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [selected?.id]);

  async function saveProfile(event) {
    event.preventDefault(); setError(''); setMessage(''); setSavingProfile(true);
    try {
      const { data } = await api.put(`/staff/students/${selected.id}`, profile);
      setProfile(data); setSelected(data);
      setStudents((rows) => rows.map((row) => row.id === data.id ? data : row));
      setMessage('Changes saved to the database.');
    } catch (failure) {
      setError(failure.response?.data?.detail || 'Student details could not be saved.');
    } finally { setSavingProfile(false); }
  }

  const filteredStudents = useMemo(() => students.filter((student) => {
    const query = search.trim().toLocaleLowerCase();
    const matchesSearch = !query || [student.name, student.usn, student.email]
      .some((value) => String(value || '').toLocaleLowerCase().includes(query));
    return matchesSearch && (!semester || String(student.semester) === semester);
  }), [students, search, semester]);
  const semesters = [...new Set(students.map((student) => student.semester))].sort((a, b) => a - b);

  const columns = [
    { key: 'usn', label: 'USN' }, { key: 'name', label: 'Student' },
    { key: 'semester', label: 'Semester' }, { key: 'cgpa', label: 'CGPA' },
  ];

  return <section className="panel student-manager"><div className="section-head"><div><h3>Student record controls</h3>
    <p className="muted">Maintain basic details, subject marks, and attendance for your department.</p></div></div>
    {error && <p className="error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    <div className="student-list-filters">
      <label>Search students<input type="search" value={search} placeholder="Name, USN or email"
        onChange={(event) => setSearch(event.target.value)} /></label>
      <label>Semester<select value={semester} onChange={(event) => setSemester(event.target.value)}>
        <option value="">All semesters</option>{semesters.map((value) => <option key={value} value={value}>{value}</option>)}
      </select></label>
      <span className="muted">{filteredStudents.length} students</span>
    </div>
    {selected && <div className="student-editor" ref={editorRef}>
      <div className="editor-heading"><UserRoundPen size={20} /><div><h4>Managing {selected.name}</h4>
        <p>{selected.usn} · {selected.department}</p></div></div>
      <form className="basic-details-form" onSubmit={saveProfile}>
        {profileFields.map((field) => <label key={field.key}>{field.label}
          {field.options
            ? <select value={profile[field.key]} onChange={(event) => setProfile({ ...profile, [field.key]: event.target.value })}>
              {[...new Set([profile[field.key], ...field.options])].map((option) => <option key={option} value={option}>{option}</option>)}
            </select>
            : <input type={field.type || 'text'} min={field.min} max={field.max} step={field.step} value={profile[field.key]}
              onChange={(event) => setProfile({ ...profile, [field.key]: field.number ? Number(event.target.value) : event.target.value })} />}
        </label>)}
        <button className="primary details-save" disabled={savingProfile}><Save size={16} />{savingProfile ? 'Saving…' : 'Save details'}</button>
      </form>
      <StaffSubjectsPanel key={selected.id} student={selected} onUpdated={onSummaryChange} />
    </div>}
    <DataTable columns={columns} rows={filteredStudents} actions={(student) =>
      <button className="select-student" aria-expanded={selected?.id === student.id} onClick={() => chooseStudent(student)}>
        {selected?.id === student.id ? 'Editing' : 'Manage'}
      </button>} />
  </section>;
}

const profileFields = [
  { key: 'name', label: 'Name' }, { key: 'usn', label: 'USN' },
  { key: 'email', label: 'Email', type: 'email' }, { key: 'phone', label: 'Phone' },
  { key: 'gender', label: 'Gender', options: ['Female', 'Male', 'Other'] },
  { key: 'age', label: 'Age', type: 'number', min: 16, max: 100, number: true },
  { key: 'semester', label: 'Semester', type: 'number', min: 1, max: 12, number: true },
  { key: 'pincode', label: 'Pincode' },
  { key: 'cgpa', label: 'CGPA', type: 'number', min: 0, max: 10, step: '0.01', number: true },
];
