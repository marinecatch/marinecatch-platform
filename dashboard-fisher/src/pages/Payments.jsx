// src/pages/Payments.jsx
import { useEffect, useState } from 'react';
import { Wallet, Clock, Package, Gauge } from 'lucide-react';
import Layout from '../components/Layout';
import { useAuth } from '../context/AuthContext';
import { getFisherPayouts } from '../services/api';
import { Card, CardHeader, StatCard, Badge, DataTable, color, space } from '@marinecatch/design-system';

export default function Payments() {
  const { user } = useAuth();
  const [data, setData]       = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState(null);

  useEffect(() => {
    if (!user) return;
    getFisherPayouts(user.id).then(r => setData(r.data)).catch(() => setError('Could not load payout summary.')).finally(() => setLoading(false));
  }, [user]);

  const columns = [
    { key: 'transaction_reference', label: 'Reference', render: p => <span style={{ fontWeight: 600 }}>{p.transaction_reference}</span> },
    { key: 'species', label: 'Species', render: p => p.species || '—' },
    { key: 'quantity_kg', label: 'Qty', render: p => p.quantity_kg ? `${p.quantity_kg}kg` : '—' },
    { key: 'lot_number', label: 'Lot #', render: p => p.lot_number || '—' },
    { key: 'payout_amount_kes', label: 'Amount', render: p => <span style={{ fontWeight: 700, color: color.success }}>KES {(p.payout_amount_kes || 0).toLocaleString()}</span> },
    { key: 'payout_status', label: 'Status', render: p => <Badge tone={{ paid: 'success', pending: 'warning', processing: 'info', failed: 'danger' }[p.payout_status] || 'neutral'}>{p.payout_status}</Badge> },
    { key: 'payout_date', label: 'Payout Date', render: p => p.payout_date ? new Date(p.payout_date).toLocaleDateString() : '—' },
  ];

  return (
    <Layout title="Payments" subtitle="Your earnings, pending payouts & settlement history">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading payments...</div>
      ) : error ? (
        <Card style={{ borderColor: color.danger, color: color.danger }}>{error}</Card>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
            <StatCard label="Total Earned" value={`KES ${data.summary.total_earned_kes.toLocaleString()}`} icon={Wallet} tone="success" />
            <StatCard label="Pending" value={`KES ${data.summary.total_pending_kes.toLocaleString()}`} icon={Clock} tone="danger" />
            <StatCard label="Orders" value={data.summary.total_orders} icon={Package} />
            <StatCard label="Consistency Score" value={data.summary.consistency_score != null ? `${data.summary.consistency_score}%` : '—'} icon={Gauge} />
          </div>

          <Card style={{ marginBottom: space(5) }}>
            <CardHeader title="Settlement Account" />
            <div style={{ fontSize: 13, color: color.text }}>
              {data.settlement_account ? (
                <>
                  {data.settlement_type || 'Account'}: <b>{data.settlement_account}</b>{' '}
                  {data.account_verified ? <Badge tone="success">Verified</Badge> : <Badge tone="danger">Not verified</Badge>}
                </>
              ) : (
                <span style={{ color: color.textFaint }}>No settlement account on file yet — contact an admin to set one up.</span>
              )}
            </div>
          </Card>

          <Card padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
              <CardHeader title="Payout History" />
            </div>
            <DataTable columns={columns} rows={data.payout_history} rowKey={p => p.transaction_reference} emptyMessage="No payouts yet." />
          </Card>
        </>
      )}
    </Layout>
  );
}
