// src/pages/Compliance.jsx
import { useEffect, useState } from 'react';
import Layout from '../components/Layout';
import {
  getComplianceProfiles, getPendingInspections, getDrafts, getClusterLeaderboard,
} from '../services/api';
import { Card, Tabs, DataTable, Badge, StatusBadge, color } from '@marinecatch/design-system';

const TABS = ['Profiles', 'Pending Inspections', 'Catch Drafts', 'Cluster Leaderboard'];

export default function Compliance() {
  const [tab, setTab]         = useState(TABS[0]);
  const [profiles, setProfiles] = useState([]);
  const [pending, setPending]   = useState([]);
  const [drafts, setDrafts]     = useState([]);
  const [leaderboard, setLeaderboard] = useState([]);
  const [leaderboardErr, setLeaderboardErr] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      getComplianceProfiles().catch(() => ({ data: { profiles: [] } })),
      getPendingInspections().catch(() => ({ data: { pending: [] } })),
      getDrafts().catch(() => ({ data: { drafts: [] } })),
      getClusterLeaderboard().catch(err => { setLeaderboardErr(err.response?.status === 403 ? 'CEO access only' : 'Unavailable'); return { data: { clusters: [] } }; }),
    ]).then(([p, i, d, l]) => {
      setProfiles(p.data.profiles || []);
      setPending(i.data.pending || []);
      setDrafts(d.data.drafts || []);
      setLeaderboard(l.data.clusters || []);
    }).finally(() => setLoading(false));
  }, []);

  const profileCols = [
    { key: 'member_id', label: 'Member ID', render: r => r.member_id || '—' },
    { key: 'user_name', label: 'Name', render: r => <span style={{ fontWeight: 600 }}>{r.user_name}</span> },
    { key: 'user_role', label: 'Role' },
    { key: 'compliance_level', label: 'Level', render: r => `L${r.compliance_level}` },
    { key: 'national_id_verified', label: 'National ID', render: r => <Badge tone={r.national_id_verified ? 'success' : 'danger'}>{r.national_id_verified ? 'Verified' : 'Unverified'}</Badge> },
    { key: 'bmu_verified', label: 'BMU', render: r => <Badge tone={r.bmu_verified ? 'success' : 'danger'}>{r.bmu_verified ? (r.bmu_name || 'Verified') : 'Unverified'}</Badge> },
    { key: 'kra_verified', label: 'KRA', render: r => <Badge tone={r.kra_verified ? 'success' : 'danger'}>{r.kra_verified ? 'Verified' : 'Unverified'}</Badge> },
    { key: 'trust_score', label: 'Trust Score', render: r => <span style={{ fontWeight: 700 }}>{r.trust_score ?? '—'}</span> },
    { key: 'total_transactions', label: 'Transactions', render: r => `${r.total_transactions ?? 0} · KES ${(r.total_value_kes || 0).toLocaleString()}` },
  ];

  const pendingCols = [
    { key: 'lot_number', label: 'Lot #', render: r => <span style={{ fontWeight: 600 }}>{r.lot_number}</span> },
    { key: 'species', label: 'Species' },
    { key: 'weight_kg', label: 'Weight', render: r => `${r.weight_kg}kg` },
    { key: 'landing_site', label: 'Landing Site', render: r => r.landing_site || '—' },
    { key: 'source_name', label: 'Source', render: r => r.source_name || '—' },
    { key: 'catch_date', label: 'Catch Date', render: r => r.catch_date ? new Date(r.catch_date).toLocaleDateString() : '—' },
  ];

  const draftCols = [
    { key: 'reference', label: 'Reference', render: r => <span style={{ fontWeight: 600 }}>{r.reference}</span> },
    { key: 'fisher_name', label: 'Fisher', render: r => <>{r.fisher_name}<div style={{ fontSize: 11, color: color.textFaint }}>{r.fisher_phone}</div></> },
    { key: 'species', label: 'Species' },
    { key: 'weight_kg', label: 'Weight', render: r => `${r.weight_kg}kg` },
    { key: 'asking_price_per_kg', label: 'Asking Price', render: r => `KES ${r.asking_price_per_kg}/kg` },
    { key: 'status', label: 'Status', render: r => <StatusBadge status={r.status} /> },
    { key: 'channel', label: 'Channel' },
    { key: 'inspection_grade', label: 'Inspection', render: r => r.inspection_grade ? `Grade ${r.inspection_grade}` : '—' },
  ];

  const leaderboardCols = [
    { key: 'name', label: 'Cluster', render: r => <span style={{ fontWeight: 600 }}>{r.name}</span> },
    { key: 'bmu_name', label: 'BMU' },
    { key: 'members_count', label: 'Members' },
    { key: 'total_earnings_kes', label: 'Total Earnings', render: r => <span style={{ color: color.success, fontWeight: 600 }}>KES {(r.total_earnings_kes || 0).toLocaleString()}</span> },
    { key: 'credit_score', label: 'Credit Score', render: r => r.credit_score ?? '—' },
    { key: 'monthly_capacity_kg', label: 'Monthly Capacity', render: r => r.monthly_capacity_kg ? `${r.monthly_capacity_kg}kg` : '—' },
  ];

  return (
    <Layout title="Compliance" subtitle="Member verification, quality inspections & catch drafts">
      <Tabs options={TABS} value={tab} onChange={setTab} />

      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading compliance data...</div>
      ) : (
        <Card padded={false}>
          {tab === 'Profiles' && (
            <DataTable columns={profileCols} rows={profiles} rowKey={r => r.id} emptyMessage="No compliance profiles found." />
          )}
          {tab === 'Pending Inspections' && (
            <DataTable columns={pendingCols} rows={pending} rowKey={r => r.lot_id} emptyMessage="Nothing awaiting inspection." />
          )}
          {tab === 'Catch Drafts' && (
            <DataTable columns={draftCols} rows={drafts} rowKey={r => r.id} emptyMessage="No catch drafts." />
          )}
          {tab === 'Cluster Leaderboard' && (
            leaderboardErr ? (
              <div style={{ padding: 20, color: color.danger }}>{leaderboardErr}</div>
            ) : (
              <DataTable columns={leaderboardCols} rows={leaderboard} emptyMessage="No active clusters." />
            )
          )}
        </Card>
      )}
    </Layout>
  );
}
