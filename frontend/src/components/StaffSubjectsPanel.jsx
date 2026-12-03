import { useEffect, useState } from 'react';
import api from '../api/client';

const emptySubject = { subject: '', marks: '', max_marks: '100', attendance: '' };

function messageFrom(failure, fallback) {
  const detail = failure.response?.data?.detail;
  return Array.isArray(detail) ? detail.map((item) => item.msg).join('; ') : detail || fallback;
}

function validSubject(row) {
  const hasMarks = row.marks !== '' || row.max_marks !== '';
  const marks = Number(row.marks);
  const maxMarks = Number(row.max_marks);
  const attendance = Number(row.attendance);
  const validMarks = !hasMarks || (row.marks !== '' && row.max_marks !== '' && Number.isFinite(marks) &&
    Number.isFinite(maxMarks) && marks >= 0 && maxMarks > 0 && marks <= maxMarks);
  const validAttendance = row.attendance === '' || (Number.isFinite(attendance) && attendance >= 0 && attendance <= 100);
  return validMarks && validAttendance && (hasMarks || row.attendance !== '');
}

export default function StaffSubjectsPanel({ student, onUpdated }) {
  const [subjects, setSubjects] = useState([]);
  const [draft, setDraft] = useState(emptySubject);
  const [loading, setLoading] = useState(true);
  const [savingSubject, setSavingSubject] = useState('');
  const [savingNew, setSavingNew] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  async function loadSubjects() {
    setLoading(true);
    try {
      const { data } = await api.get(`/staff/students/${student.id}/subjects`);
      setSubjects(data.map((row) => ({ ...row,
        marks: row.marks ?? '', max_marks: row.max_marks ?? '', attendance: row.attendance ?? '',
      })));
      setError('');
    } catch (failure) { setError(messageFrom(failure, 'Unable to load subject records.')); }
    finally { setLoading(false); }
  }

  useEffect(() => { loadSubjects(); }, [student.id]);

  function updateSubject(subjectName, field, value) {
    setSubjects((rows) => rows.map((row) => row.subject === subjectName ? { ...row, [field]: value } : row));
  }

  async function saveSubject(row) {
    setError(''); setMessage(''); setSavingSubject(row.subject);
    try {
      const payload = {};
      if (row.marks !== '' || row.max_marks !== '') {
        payload.marks = Number(row.marks);
        payload.max_marks = Number(row.max_marks);
      }
      if (row.attendance !== '') payload.attendance = Number(row.attendance);
      await api.put(`/staff/students/${student.id}/subjects/${encodeURIComponent(row.subject)}`, payload);
      setMessage(`${row.subject} updated.`);
      await loadSubjects();
      await onUpdated();
    } catch (failure) { setError(messageFrom(failure, 'Subject changes could not be saved.')); }
    finally { setSavingSubject(''); }
  }

  async function addSubject(event) {
    event.preventDefault(); setError(''); setMessage(''); setSavingNew(true);
    try {
      await api.post(`/staff/students/${student.id}/subjects`, {
        subject: draft.subject.trim(), marks: Number(draft.marks),
        max_marks: Number(draft.max_marks), attendance: Number(draft.attendance),
      });
      setDraft(emptySubject); setMessage(`${draft.subject.trim()} added.`);
      await loadSubjects();
      await onUpdated();
    } catch (failure) { setError(messageFrom(failure, 'Subject could not be added.')); }
    finally { setSavingNew(false); }
  }

  async function removeSubject(row) {
    if (!window.confirm(`Remove ${row.subject} marks and attendance for ${student.name}?`)) return;
    setError(''); setMessage(''); setSavingSubject(row.subject);
    try {
      await api.delete(`/staff/students/${student.id}/subjects/${encodeURIComponent(row.subject)}`);
      setMessage(`${row.subject} removed.`);
      await loadSubjects();
      await onUpdated();
    } catch (failure) { setError(messageFrom(failure, 'Subject could not be removed.')); }
    finally { setSavingSubject(''); }
  }

  return <section className="subject-editor"><div className="section-head"><div><h4>Subject marks and attendance</h4>
    <p className="muted">Edit academic records for {student.usn}.</p></div></div>
    {error && <p className="error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    {loading ? <p className="muted" role="status">Loading subjects…</p> : <div className="subject-list">
      {subjects.map((row) => <div className="subject-row" key={row.subject}>
        <strong>{row.subject}</strong>
        <label>Marks<input aria-label={`${row.subject} marks`} type="number" min="0" max={row.max_marks || 1000} step="0.01" value={row.marks}
          onChange={(event) => updateSubject(row.subject, 'marks', event.target.value)} /></label>
        <label>Max marks<input aria-label={`${row.subject} maximum marks`} type="number" min="0.01" max="1000" step="0.01" value={row.max_marks}
          onChange={(event) => updateSubject(row.subject, 'max_marks', event.target.value)} /></label>
        <label>Attendance %<input aria-label={`${row.subject} attendance`} type="number" min="0" max="100" step="0.1" value={row.attendance}
          onChange={(event) => updateSubject(row.subject, 'attendance', event.target.value)} /></label>
        <div className="subject-actions"><button className="primary" type="button" disabled={!validSubject(row) || savingSubject === row.subject || loading}
          onClick={() => saveSubject(row)}>{savingSubject === row.subject ? 'Saving…' : 'Save'}</button>
          <button className="table-action" type="button" disabled={savingSubject === row.subject || loading} onClick={() => removeSubject(row)}>Remove</button></div>
        {!validSubject(row) && <p className="error subject-validation" role="alert">Marks must be between 0 and max marks; attendance must be between 0 and 100.</p>}
      </div>)}
      {!subjects.length && <p className="muted">No subjects recorded yet.</p>}
    </div>}
    <form className="add-subject-form" onSubmit={addSubject}>
      <label>New subject<input required minLength="2" maxLength="120" value={draft.subject}
        onChange={(event) => setDraft({ ...draft, subject: event.target.value })} /></label>
      <label>Marks<input required type="number" min="0" max={draft.max_marks || 1000} step="0.01" value={draft.marks}
        onChange={(event) => setDraft({ ...draft, marks: event.target.value })} /></label>
      <label>Max marks<input required type="number" min="0.01" max="1000" step="0.01" value={draft.max_marks}
        onChange={(event) => setDraft({ ...draft, max_marks: event.target.value })} /></label>
      <label>Attendance %<input required type="number" min="0" max="100" step="0.1" value={draft.attendance}
        onChange={(event) => setDraft({ ...draft, attendance: event.target.value })} /></label>
      <button className="primary" disabled={savingNew || draft.subject.trim().length < 2 || !validSubject(draft)}>
        {savingNew ? 'Adding…' : 'Add subject'}</button>
    </form>
  </section>;
}
