// src/pages/Users.jsx
import { useEffect, useState } from 'react';
import { RefreshCw, Search, Users as UsersIcon, Anchor, ShoppingBag, Boxes } from 'lucide-react';
import Layout from '../components/Layout';
import { getUsers } from '../services/api';
import { Card, StatCard, Badge, Button, DataTable, inputStyle, color, space } from '@marinecatch/design-system';

const ROLE_TONE = { admin: 'accent', fisher: 'success', buyer: 'info', supplier: 'warning' };

const RoleBadge = ({ role }) => {
  const r = role?.toLowerCase().replace('userrole.', '');
  return <Badge tone={ROLE_TONE[r] || 'neutral'}>{r}</Badge>;
};

export default function Users() {
  const [users, setUsers]     = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch]   = useState('');
  const [role, setRole]       = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const res = await getUsers();
      setUsers(Array.isArray(res.data) ? res.data : res.data?.users || []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const filtered = users.filter(u => {
    const matchSearch = !search ||
      u.name?.toLowerCase().includes(search.toLowerCase()) ||
      u.email?.toLowerCase().includes(search.toLowerCase()) ||
      u.phone?.includes(search);
    const matchRole = !role || u.role?.toLowerCase().includes(role);
    return matchSearch && matchRole;
  });

  const counts = {
    total:    users.length,
    fishers:  users.filter(u => u.role?.toLowerCase().includes('fisher')).length,
    buyers:   users.filter(u => u.role?.toLowerCase().includes('buyer')).length,
    suppliers:users.filter(u => u.role?.toLowerCase().includes('supplier')).length,
  };

  const columns = [
    { key: 'name', label: 'Name', render: r => <span style={{ fontWeight: 600, color: color.ink }}>{r.name}</span> },
    { key: 'email', label: 'Email' },
    { key: 'phone', label: 'Phone' },
    { key: 'role', label: 'Role', render: r => <RoleBadge role={r.role} /> },
    { key: 'location', label: 'Location', render: r => <span style={{ textTransform: 'capitalize' }}>{r.location || '—'}</span> },
    { key: 'is_active', label: 'Status', render: r => <Badge tone={r.is_active ? 'success' : 'danger'}>{r.is_active ? 'Active' : 'Inactive'}</Badge> },
    { key: 'created_at', label: 'Joined', render: r => r.created_at ? new Date(r.created_at).toLocaleDateString('en-KE') : '—' },
  ];

  return (
    <Layout title="Users" subtitle="Fishers, buyers, suppliers and partners">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
        <StatCard label="Total Users" value={counts.total} icon={UsersIcon} />
        <StatCard label="Fishers" value={counts.fishers} icon={Anchor} tone="success" />
        <StatCard label="Buyers" value={counts.buyers} icon={ShoppingBag} />
        <StatCard label="Suppliers" value={counts.suppliers} icon={Boxes} tone="accent" />
      </div>

      <Card style={{ marginBottom: space(4), display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        <Search size={16} color={color.textFaint} />
        <input value={search} onChange={e => setSearch(e.target.value)}
          placeholder="Search by name, email or phone..."
          style={{ ...inputStyle, flex: 1, minWidth: 200 }} />
        <select value={role} onChange={e => setRole(e.target.value)} style={{ ...inputStyle, width: 'auto' }}>
          <option value="">All Roles</option>
          <option value="fisher">Fishers</option>
          <option value="buyer">Buyers</option>
          <option value="supplier">Suppliers</option>
          <option value="admin">Admin</option>
        </select>
        <Button variant="ghost" size="sm" onClick={load}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </Card>

      <Card padded={false}>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: color.textMuted }}>Loading users...</div>
        ) : (
          <DataTable columns={columns} rows={filtered} rowKey={r => r.id} emptyMessage="No users match this filter." />
        )}
      </Card>
    </Layout>
  );
}
