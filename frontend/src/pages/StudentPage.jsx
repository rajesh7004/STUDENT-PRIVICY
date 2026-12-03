import { useEffect, useState } from 'react';
import { LockKeyhole } from 'lucide-react';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import api from '../api/client';
import ChartCard from '../components/ChartCard';
import DataTable from '../components/DataTable';
import Navbar from '../components/Navbar';
import StatCard from '../components/StatCard';

export default function StudentPage() {
  const [data, setData] = useState({ profile: null, marks: [], attendance: [], placement: null, rank: null });
  const [error, setError] = useState('');
  const [rankError, setRankError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function loadDashboard() {
      const [profile, marks, attendance, placement, rank] = await Promise.allSettled([
        api.get('/student/me'), api.get('/student/my-marks'), api.get('/student/my-attendance'),
        api.get('/student/my-placement'), api.get('/student/rank-band'),
      ]);
      if (!active) return;
      if (profile.status === 'fulfilled') {
        setData({
          profile: profile.value.data,
          marks: marks.status === 'fulfilled' ? marks.value.data : [],
          attendance: attendance.status === 'fulfilled' ? attendance.value.data : [],
          placement: placement.status === 'fulfilled' ? placement.value.data : null,
          rank: rank.status === 'fulfilled' ? rank.value.data : null,
        });
        if (rank.status === 'rejected') {
          setRankError(rank.reason.response?.data?.detail || 'Class standing is temporarily unavailable.');
        }
      } else {
        setError(profile.reason.response?.data?.detail || 'Unable to load your profile. Please try again.');
      }
      setLoading(false);
    }
    loadDashboard();
    return () => { active = false; };
  }, []);

  const profile = data.profile;
  return <><Navbar /><main><div className="page-title"><div><p className="eyebrow">STUDENT PORTAL</p>
    <h1>Your academic snapshot</h1><p className="muted">Your records are visible only to you.</p></div>
    <span className="secure"><LockKeyhole size={15} /> Private to you</span></div>
    {error && <p className="error" role="alert">{error}</p>}
    {rankError && <p className="muted" role="status">Class standing unavailable: {rankError}</p>}
    {loading && <p className="muted" role="status">Loading your academic records…</p>}
    {profile && <div className="grid three"><section className="profile"><div className="avatar">{profile.name.split(' ').map((part) => part[0]).join('').slice(0, 2)}</div>
      <div><p className="eyebrow">YOUR PROFILE</p><h2>{profile.name}</h2><p className="muted">{profile.department} · Semester {profile.semester}</p></div>
      <div className="cgpa"><strong>{profile.cgpa.toFixed(2)}</strong><small>CGPA</small></div></section>
      <StatCard title="Class standing" value={data.rank?.band || '—'} subtitle="DP statistics · approximate" icon="↗" />
      <StatCard title="Placement status" value={data.placement?.status || 'In progress'}
        subtitle={data.placement?.status === 'Placed'
          ? `${data.placement.company} · ₹${data.placement.package_lpa} LPA`
          : data.placement?.status === 'Not Placed' ? 'No placement offer recorded'
            : data.placement?.status === 'Not Eligible Yet' ? 'Placement eligibility has not started'
              : 'Keep building your profile'} icon="✦" /></div>}
    {profile && <section className="panel"><div className="section-head"><div><h3>Your student details</h3>
      <p className="muted">Personal and academic information linked to your login.</p></div></div>
      <dl className="student-details">
        <div><dt>USN</dt><dd>{profile.usn}</dd></div>
        <div><dt>Name</dt><dd>{profile.name}</dd></div>
        <div><dt>Email</dt><dd>{profile.email}</dd></div>
        <div><dt>Phone</dt><dd>{profile.phone}</dd></div>
        <div><dt>Gender</dt><dd>{profile.gender}</dd></div>
        <div><dt>Age</dt><dd>{profile.age}</dd></div>
        <div><dt>Department</dt><dd>{profile.department}</dd></div>
        <div><dt>Semester</dt><dd>{profile.semester}</dd></div>
        <div><dt>Pincode</dt><dd>{profile.pincode}</dd></div>
        <div><dt>CGPA</dt><dd>{Number(profile.cgpa).toFixed(2)}</dd></div>
      </dl></section>}
    <div className="grid two"><section className="panel"><div className="section-head"><div><h3>Your marks</h3><p className="muted">Subject results linked to your account.</p></div></div>
      <DataTable columns={[{ key: 'subject', label: 'Subject' }, { key: 'semester', label: 'Semester' },
        { key: 'marks', label: 'Marks' }, { key: 'max_marks', label: 'Out of' }]} rows={data.marks} /></section>
      <ChartCard title="Your attendance" note="Personal record"><ResponsiveContainer width="100%" height={250}>
        <BarChart data={data.attendance}><XAxis dataKey="subject" /><YAxis domain={[0, 100]} /><Tooltip />
          <Bar dataKey="percentage" fill="#48a98b" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer></ChartCard></div>
  </main></>;
}
