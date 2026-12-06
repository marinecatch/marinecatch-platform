// src/components/Layout.jsx
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import {
  LayoutDashboard, Package, Fish, CreditCard,
  Wallet, Users, Truck, BarChart2, Waves, ArrowLeftRight, TrendingUp,
  ShieldCheck, Globe2, Handshake, FileText, Mail, MessageCircle, Network,
} from 'lucide-react';
import { AppShell } from '@marinecatch/design-system';

const navSections = [
  {
    label: 'Operations',
    items: [
      { path: '/',          label: 'Dashboard',     icon: LayoutDashboard },
      { path: '/inventory', label: 'Inventory',     icon: Fish },
      { path: '/orders',    label: 'Orders',        icon: Package },
    ]
  },
  {
    label: 'Finance',
    items: [
      { path: '/payments',  label: 'Payments',      icon: CreditCard },
      { path: '/payouts',   label: 'Fisher Payouts',icon: Wallet },
      { path: '/settlement', label: 'Settlement',   icon: ArrowLeftRight },
      { path: '/lpo',       label: 'LPO Orders',    icon: FileText },
    ]
  },
  {
    label: 'Intelligence',
    items: [
      { path: '/analytics', label: 'Analytics',  icon: BarChart2 },
      { path: '/ceo',       label: 'Executive',  icon: TrendingUp },
      { path: '/intelligence', label: 'Geography & Species', icon: Globe2 },
    ]
  },
  {
    label: 'Network',
    items: [
      { path: '/users',     label: 'Users',         icon: Users },
      { path: '/logistics', label: 'Logistics',     icon: Truck },
      { path: '/logistics-network', label: 'Logistics Network', icon: Network },
      { path: '/compliance', label: 'Compliance',   icon: ShieldCheck },
    ]
  },
  {
    label: 'Growth',
    items: [
      { path: '/sales',     label: 'Sales & CRM',   icon: Handshake },
      { path: '/newsletter', label: 'Newsletter',   icon: Mail },
      { path: '/whatsapp-inbox', label: 'WhatsApp Inbox', icon: MessageCircle },
    ]
  },
];

export default function Layout({ children, title, subtitle, headerAction }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => { logout(); navigate('/login'); };

  return (
    <AppShell
      navSections={navSections}
      portalLabel="Admin Portal"
      user={user}
      userLabel={user?.name || 'Admin'}
      onLogout={handleLogout}
      title={title}
      subtitle={subtitle}
      headerAction={headerAction}
    >
      {children}
    </AppShell>
  );
}
