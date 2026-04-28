import { Link } from 'react-router-dom';

export default function Navbar() {
  return (
    <nav>
      <Link to="/">Home</Link> | 
      <Link to="/login">Login</Link> | 
      <Link to="/register">Register</Link> | 
      <Link to="/client">Client Portal</Link> | 
      <Link to="/tags">Tag Management</Link> | 
      <Link to="/admin">Admin</Link>
    </nav>
  );
}