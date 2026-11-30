// src/pages/Payments.jsx
import { useEffect, useState } from 'react';
import { RefreshCw, Receipt, Wallet, Clock } from 'lucide-react';
import Layout from '../components/Layout';
import api from '../services/api';
import { Card, CardHeader, StatCard, StatusBadge, Button, DataTable, color, space } from '@marinecatch/design-system';

export default function Payments() {
  const [payments, setPayments] = useState([]);
  const [loading, setLoading]   = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.get('/api/v1/payments/');
      setPayments(Array.isArray(res.data) ? res.data : res.data?.payments || []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const totalPaid    = payments.filter(p => p.payment_status === 'paid').reduce((s, p) => s + (p.total_amount || 0), 0);
  const totalPending = payments.filter(p => p.payment_status === 'pending' || p.payment_status === 'processing').length;

  const columns = [
    { key: 'transaction_reference', label: 'Reference', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.transaction_reference}</span> },
    { key: 'order_id', label: 'Order', render: r => <span style={{ fontSize: 12 }}>{r.order_id}</span> },
    { key: 'total_amount', label: 'Amount', render: r => <span style={{ fontWeight: 700, color: color.success }}>KES {(r.total_amount || 0).toLocaleString()}</span> },
    { key: 'payment_method', label: 'Channel', render: r => <span style={{ textTransform: 'uppercase', fontSize: 12, color: color.textMuted }}>{r.payment_method}</span> },
    { key: 'payment_status', label: 'Status', render: r => <StatusBadge status={r.payment_status} /> },
    { key: 'payout_status', label: 'Payout', render: r => <StatusBadge status={r.payout_status} /> },
    { key: 'created_at', label: 'Date', render: r => r.created_at ? new Date(r.created_at).toLocaleDateString('en-KE') : '—' },
  ];

  return (
    <Layout title="Payments" subtitle="All M-Pesa and payment transactions">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
        <StatCard label="Total Transactions" value={payments.length} icon={Receipt} />
        <StatCard label="Total Received" value={`KES ${Math.round(totalPaid).toLocaleString()}`} icon={Wallet} tone="success" />
        <StatCard label="Pending" value={totalPending} icon={Clock} tone={totalPending > 0 ? 'danger' : 'default'} />
      </div>

      <Card padded={false}>
        <div style={{ padding: `${space(4)} ${space(5)}`, borderBottom: `1px solid ${color.border}` }}>
          <CardHeader
            title="Payment Transactions"
            action={<Button variant="ghost" size="sm" onClick={load}><RefreshCw size={13} /> Refresh</Button>}
          />
        </div>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: color.textMuted }}>Loading payments...</div>
        ) : (
          <DataTable columns={columns} rows={payments} rowKey={r => r.id} emptyMessage="No payment transactions yet." />
        )}
      </Card>
    </Layout>
  );
}
