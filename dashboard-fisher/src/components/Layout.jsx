// src/components/Layout.jsx
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Fish, Plus, Wallet, ShieldCheck, BarChart2 } from 'lucide-react';
import { AppShell } from '@marinecatch/design-system';

const navSections = [
  { items: [
    { path: '/',           label: 'My Catch',              icon: Fish },
    { path: '/log-catch',  label: 'Log Catch',              icon: Plus },
    { path: '/payments',   label: 'Payments',                icon: Wallet },
    { path: '/compliance', label: 'Compliance & Reputation', icon: ShieldCheck },
    { path: '/prices',     label: 'Market Prices',           icon: BarChart2 },
  ]},
];

export default function Layout({ children, title, subtitle, headerAction }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => { logout(); navigate('/login'); };

  return (
    <AppShell
      navSections={navSections}
      portalLabel="Fisher Portal"
      user={user}
      userLabel={user?.name || 'Fisher'}
      onLogout={handleLogout}
      title={title}
      subtitle={subtitle}
      headerAction={headerAction}
    >
      {children}
    </AppShell>
  );
}
