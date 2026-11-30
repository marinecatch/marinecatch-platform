// src/pages/Newsletter.jsx
import { useEffect, useState } from 'react';
import { Users, UserPlus, Tag } from 'lucide-react';
import Layout from '../components/Layout';
import { getNewsletterSubscribers, getNewsletterOverview, deleteNewsletterSubscriber } from '../services/api';
import {
  Card, StatCard, StatusBadge, Button, DataTable,
  color, space, inputStyle,
} from '@marinecatch/design-system';

export default function Newsletter() {
  const [overview, setOverview] = useState(null);
  const [subs, setSubs]         = useState([]);
  const [filter, setFilter]     = useState('');
  const [loading, setLoading]   = useState(true);

  const load = () => {
    setLoading(true);
    Promise.all([
      getNewsletterOverview(),
      getNewsletterSubscribers(filter ? { stakeholder_type: filter } : {}),
    ]).then(([o, s]) => {
      setOverview(o.data);
      setSubs(s.data.subscribers || []);
    }).catch(console.error).finally(() => setLoading(false));
  };

  useEffect(load, [filter]);

  const remove = async (id, email) => {
    if (!window.confirm(`Remove ${email} from the newsletter?`)) return;
    try {
      await deleteNewsletterSubscriber(id);
      setSubs(subs.filter(s => s.id !== id));
    } catch (e) {
      alert('Could not remove subscriber.');
    }
  };

  const columns = [
    { key: 'name', label: 'Name', render: r => r.name || '—' },
    { key: 'email', label: 'Email' },
    { key: 'organization', label: 'Organization', render: r => r.organization || '—' },
    { key: 'stakeholder_type', label: 'Type', render: r => r.stakeholder_type || '—' },
    { key: 'country', label: 'Country', render: r => r.country || '—' },
    { key: 'source', label: 'Source', render: r => r.source || r.utm_source || '—' },
    { key: 'status', label: 'Status', render: r => <StatusBadge status={r.status} /> },
    { key: 'created_at', label: 'Joined', render: r => r.created_at ? new Date(r.created_at).toLocaleDateString() : '—' },
    { key: 'action', label: '', render: r => (
      <Button size="sm" variant="danger" onClick={() => remove(r.id, r.email)}>Remove</Button>
    ) },
  ];

  return (
    <Layout title="Newsletter" subtitle="Subscriber list & engagement by stakeholder type">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading newsletter data...</div>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
            <StatCard label="Confirmed Subscribers" value={overview.total_subscribers} icon={Users} />
            <StatCard label="New This Week" value={overview.new_this_week} icon={UserPlus} tone="success" />
            {Object.entries(overview.breakdown_by_type || {}).map(([k, v]) => (
              <StatCard key={k} label={k} value={v} icon={Tag} tone="accent" />
            ))}
          </div>

          <Card padded={false}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: `${space(4)} ${space(5)} 0` }}>
              <div style={{ fontWeight: 700, color: color.ink, fontSize: 14.5 }}>Subscribers</div>
              <select value={filter} onChange={e => setFilter(e.target.value)} style={{ ...inputStyle, width: 'auto', padding: '6px 10px', fontSize: 12.5 }}>
                <option value="">All types</option>
                {Object.keys(overview.breakdown_by_type || {}).map(k => <option key={k} value={k}>{k}</option>)}
              </select>
            </div>
            <div style={{ marginTop: space(3) }}>
              <DataTable columns={columns} rows={subs} rowKey={r => r.id} emptyMessage="No subscribers." />
            </div>
          </Card>
        </>
      )}
    </Layout>
  );
}
