import { useEffect, useState } from 'react';
import api from '../api/client';
import Navbar from '../components/Navbar';
import StatCard from '../components/StatCard';
import StaffStudentManager from '../components/StaffStudentManager';

export default function StaffPage() {
  const [staff, setStaff] = useState(null);
  const [summary, setSummary] = useState(null);
  const [summaryError, setSummaryError] = useState('');
  const [summaryLoading, setSummaryLoading] = useState(true);

  useEffect(() => {
    api.get('/auth/me').then(({ data }) => setStaff(data)).catch(() => setStaff(null));
  }, []);

  async function refreshSummary() {
    setSummaryLoading(true); setSummaryError('');
    try { setSummary((await api.get('/staff/summary')).data); }
    catch (failure) { setSummaryError(failure.response?.data?.detail || 'Unable to load department summary.'); }
    finally { setSummaryLoading(false); }
  }

  useEffect(() => { refreshSummary(); }, []);

  const name = staff?.username || 'staff member';
  const department = staff?.department;
  const totalStudents = summaryLoading ? 'Loading...' : summaryError ? 'Unavailable' : summary?.total_students ?? '—';
  const passingPercentage = summaryLoading ? 'Loading...'
    : summaryError ? 'Unavailable'
      : summary?.passing_percentage == null ? 'No marks yet' : `${summary.passing_percentage}%`;
  const departmentName = summaryLoading ? 'Loading...'
    : summaryError ? 'Unavailable' : summary?.department || department || '—';

  return <><Navbar /><main>
    <div className="page-title"><div><p className="eyebrow">STAFF WORKSPACE</p>
      <h1>Welcome, {name}</h1>
      <p className="muted">{department ? `Department: ${department}. ` : ''}Manage student records for your department.</p>
    </div></div>
    {summaryError && <p className="error" role="alert">{summaryError}</p>}
    <div className="grid staff-summary-cards" aria-busy={summaryLoading}>
      <StatCard title="Total students" value={totalStudents}
        subtitle={summary ? `${summary.no_marks_yet} no marks yet` : 'Department total'} />
      <StatCard title="Overall passing %" value={passingPercentage}
        subtitle={summary ? `${summary.passed} passed · ${summary.failed} failed` : 'Students with marks recorded'} />
      <StatCard title="Department" value={departmentName}
        subtitle="Your assigned department" />
    </div>
    <StaffStudentManager onSummaryChange={refreshSummary} />
  </main></>;
}
