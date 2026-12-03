import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function ProtectedRoute({ role, children }) {
  const { role: activeRole } = useAuth();
  if (!localStorage.getItem('token')) return <Navigate to="/login" replace />;
  if (role && activeRole !== role) return <Navigate to={`/${activeRole || 'login'}`} replace />;
  return children;
}
