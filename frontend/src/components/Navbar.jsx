import { LogOut, ShieldCheck } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function Navbar() {
  const { role, logout } = useAuth();
  const navigate = useNavigate();

  function signOut() {
    logout();
    navigate('/login');
  }

  return <header><div className="brand"><ShieldCheck /><span>Privacy Preserving<br />University Analysis</span></div>
    <div className="right"><span className="badge">{role}</span>
      <button className="icon" onClick={signOut}><LogOut size={17} /> Logout</button></div></header>;
}
