// src/pages/Payouts.jsx
import { useEffect, useState } from 'react';
import { RefreshCw, Banknote, Wallet, Clock } from 'lucide-react';
import Layout from '../components/Layout';
import api from '../services/api';
import { Card, CardHeader, StatCard, StatusBadge, Button, DataTable, color, space } from '@marinecatch/design-system';

export default function Payouts() {
  const [payouts, setPayouts] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.get('/api/v1/payouts/');
      setPayouts(Array.isArray(res.data) ? res.data : res.data?.payouts || []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const totalPaid    = payouts.filter(p => p.payout_status === 'paid').reduce((s, p) => s + (p.supplier_amount || 0), 0);
  const totalPending = payouts.filter(p => p.payout_status === 'pending').reduce((s, p) => s + (p.supplier_amount || 0), 0);

  const columns = [
    { key: 'transaction_reference', label: 'Reference', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.transaction_reference}</span> },
    { key: 'order_id', label: 'Order', render: r => <span style={{ fontSize: 12 }}>{r.order_id}</span> },
    { key: 'supplier_amount', label: 'Fisher Amount', render: r => <span style={{ fontWeight: 700, color: color.success }}>KES {(r.supplier_amount || 0).toLocaleString()}</span> },
    { key: 'marinecatch_amount', label: 'MC Amount', render: r => <span style={{ fontWeight: 700, color: color.primary }}>KES {(r.marinecatch_amount || 0).toLocaleString()}</span> },
    { key: 'payout_status', label: 'Payout Status', render: r => <StatusBadge status={r.payout_status} /> },
    { key: 'mpesa_receipt_number', label: 'Receipt', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12, color: color.textMuted }}>{r.mpesa_receipt_number || '—'}</span> },
    { key: 'created_at', label: 'Date', render: r => r.created_at ? new Date(r.created_at).toLocaleDateString('en-KE') : '—' },
  ];

  return (
    <Layout title="Fisher Payouts" subtitle="Supplier and fisher payment management">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
        <StatCard label="Total Payouts" value={payouts.length} icon={Banknote} />
        <StatCard label="Paid Out" value={`KES ${Math.round(totalPaid).toLocaleString()}`} icon={Wallet} tone="success" />
        <StatCard label="Pending Payout" value={`KES ${Math.round(totalPending).toLocaleString()}`} icon={Clock} tone={totalPending > 0 ? 'danger' : 'default'} />
      </div>

      <Card padded={false}>
        <div style={{ padding: `${space(4)} ${space(5)}`, borderBottom: `1px solid ${color.border}` }}>
          <CardHeader
            title="Fisher Payout Records"
            action={<Button variant="ghost" size="sm" onClick={load}><RefreshCw size={13} /> Refresh</Button>}
          />
        </div>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: color.textMuted }}>Loading payouts...</div>
        ) : (
          <DataTable columns={columns} rows={payouts} rowKey={r => r.id} emptyMessage="No payout records yet. Payouts are triggered after order delivery." />
        )}
      </Card>
    </Layout>
  );
}
