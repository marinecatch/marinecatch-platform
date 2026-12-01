// src/components/Layout.jsx
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { Store, ShoppingCart, Package, FileText, TrendingUp } from 'lucide-react';
import { AppShell } from '@marinecatch/design-system';

export default function Layout({ children, title, subtitle, headerAction }) {
  const { user, logout } = useAuth();
  const { items }         = useCart();
  const navigate          = useNavigate();

  const handleLogout = () => { logout(); navigate('/login'); };

  const navSections = [
    { items: [
      { path: '/',       label: 'Marketplace',   icon: Store },
      { path: '/cart',   label: 'Cart',          icon: ShoppingCart, badge: items.length || undefined },
      { path: '/orders', label: 'My Orders',     icon: Package },
      { path: '/lpo',    label: 'LPO Request',   icon: FileText },
      { path: '/prices', label: 'Market Prices', icon: TrendingUp },
    ]},
  ];

  return (
    <AppShell
      navSections={navSections}
      portalLabel="Buyer Portal"
      user={user}
      userLabel={user?.business_name || user?.name || 'Buyer'}
      onLogout={handleLogout}
      title={title}
      subtitle={subtitle}
      headerAction={headerAction}
    >
      {children}
    </AppShell>
  );
}
