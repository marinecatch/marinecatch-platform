// src/pages/Compliance.jsx
import { useEffect, useState } from 'react';
import { Gauge, ShieldCheck, Receipt } from 'lucide-react';
import Layout from '../components/Layout';
import { useAuth } from '../context/AuthContext';
import { getMyComplianceProfile, getMyInspections, getMyCluster } from '../services/api';
import { Card, CardHeader, StatCard, Badge, DataTable, color, space } from '@marinecatch/design-system';

function VerifyBadge({ ok, yes = 'Verified', no = 'Unverified' }) {
  return <Badge tone={ok ? 'success' : 'danger'}>{ok ? yes : no}</Badge>;
}

export default function Compliance() {
  const { user } = useAuth();
  const [profile, setProfile]   = useState(null);
  const [inspections, setInspections] = useState([]);
  const [cluster, setCluster]   = useState(null);
  const [loading, setLoading]   = useState(true);

  useEffect(() => {
    if (!user) return;
    Promise.all([
      getMyComplianceProfile(user.id).catch(() => ({ data: null })),
      getMyInspections().catch(() => ({ data: { inspections: [] } })),
      getMyCluster().catch(() => ({ data: null })),
    ]).then(([p, i, c]) => {
      setProfile(p.data);
      setInspections(i.data.inspections || []);
      setCluster(c.data);
    }).finally(() => setLoading(false));
  }, [user]);

  const columns = [
    { key: 'lot_number', label: 'Lot #', render: ins => <span style={{ fontWeight: 600 }}>{ins.lot_number}</span> },
    { key: 'species', label: 'Species' },
    { key: 'grade', label: 'Grade', render: ins => <Badge tone={['A', 'A+'].includes(ins.grade) ? 'success' : 'warning'}>{ins.grade}</Badge> },
    { key: 'inspector_name', label: 'Inspector', render: ins => ins.inspector_name || '—' },
    { key: 'inspected_at', label: 'Date', render: ins => ins.inspected_at ? new Date(ins.inspected_at).toLocaleDateString() : '—' },
    { key: 'notes', label: 'Notes', render: ins => ins.notes || '—' },
  ];

  return (
    <Layout title="Compliance & Reputation" subtitle="Your verification status, trust score & catch quality history">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading your profile...</div>
      ) : (
        <>
          {profile && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
              <StatCard label="Trust Score" value={profile.trust_score ?? '—'} icon={Gauge} />
              <StatCard label="Compliance Level" value={`L${profile.compliance_level}`} icon={ShieldCheck} tone="success" />
              <StatCard label="Transactions" value={profile.total_transactions ?? 0} icon={Receipt} />
            </div>
          )}

          <Card style={{ marginBottom: space(5) }}>
            <CardHeader title="Verification Status" />
            <div style={{ display: 'flex', gap: space(6), flexWrap: 'wrap', fontSize: 13.5 }}>
              <div>National ID: {profile ? <VerifyBadge ok={profile.national_id_verified} /> : '—'}</div>
              <div>BMU Membership: {profile ? <VerifyBadge ok={profile.bmu_verified} yes={profile.bmu_name || 'Verified'} /> : '—'}</div>
              <div>KRA PIN: {profile ? <VerifyBadge ok={profile.kra_verified} /> : '—'}</div>
            </div>
          </Card>

          {cluster && (
            <Card style={{ marginBottom: space(5) }}>
              <CardHeader title="Your Cluster" />
              <div style={{ fontSize: 13.5, color: color.text }}>{cluster.name} · {cluster.members_count} members · credit score {cluster.credit_score ?? '—'}</div>
            </Card>
          )}

          <Card padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
              <CardHeader title="Catch Inspection History" />
            </div>
            <DataTable columns={columns} rows={inspections} rowKey={ins => ins.lot_number} emptyMessage="No inspections yet." />
          </Card>
        </>
      )}
    </Layout>
  );
}
