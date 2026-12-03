import { Navigate, Route, Routes } from 'react-router-dom';
import ProtectedRoute from './components/ProtectedRoute';
import { useAuth } from './context/AuthContext';
import AdminPage from './pages/AdminPage';
import LoginPage from './pages/LoginPage';
import StaffPage from './pages/StaffPage';
import StudentPage from './pages/StudentPage';
import RegisterStaffPage from './pages/RegisterStaffPage';
import RegisterStudentPage from './pages/RegisterStudentPage';

export default function App() {
  const { role } = useAuth();
  return <Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route path="/admin" element={<ProtectedRoute role="admin"><AdminPage /></ProtectedRoute>} />
    <Route path="/admin/register-staff" element={<ProtectedRoute role="admin"><RegisterStaffPage /></ProtectedRoute>} />
    <Route path="/admin/register-student" element={<ProtectedRoute role="admin"><RegisterStudentPage /></ProtectedRoute>} />
    <Route path="/staff" element={<ProtectedRoute role="staff"><StaffPage /></ProtectedRoute>} />
    <Route path="/student" element={<ProtectedRoute role="student"><StudentPage /></ProtectedRoute>} />
    <Route path="*" element={<Navigate to={role ? `/${role}` : '/login'} replace />} />
  </Routes>;
}
