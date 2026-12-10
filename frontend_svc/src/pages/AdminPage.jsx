import AdminPanel from '../components/AdminPanel.jsx';

// Admin tab (admins only): analytics, AI ops, governance and users for the active environment.
export default function AdminPage({ environments }) {
  return <AdminPanel environments={environments} />;
}
