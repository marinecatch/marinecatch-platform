// src/pages/Settlement.jsx
import { useEffect, useState } from 'react';
import { RefreshCw, TrendingUp, TrendingDown, DollarSign, Clock } from 'lucide-react';
import Layout from '../components/Layout';
import api from '../services/api';
import { Card, CardHeader, StatCard, StatusBadge, Badge, Button, Tabs, DataTable, color, font, space } from '@marinecatch/design-system';

export default function Settlement() {
  const [data, setData]               = useState(null);
  const [receivables, setReceivables] = useState([]);
  const [pending, setPending]         = useState([]);
  const [loading, setLoading]         = useState(true);
  const [tab, setTab]                 = useState('Receivables');

  const load = async () => {
    setLoading(true);
    try {
      const [c, r, p] = await Promise.allSettled([
        api.get('/api/v1/settlement/working-capital'),
        api.get('/api/v1/settlement/receivables'),
        api.get('/api/v1/settlement/supplier-payments/pending'),
      ]);
      if (c.status === 'fulfilled') setData(c.value.data);
      if (r.status === 'fulfilled') setReceivables(r.value.data?.receivables || r.value.data || []);
      if (p.status === 'fulfilled') setPending(p.value.data?.payments || p.value.data || []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const fmt = (n) => `KES ${(n || 0).toLocaleString()}`;
  const rec = data?.receivables || {};
  const pay = data?.payables || {};
  const wc  = data?.working_capital;

  const receivablesColumns = [
    { key: 'invoice_number', label: 'Invoice', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.invoice_number}</span> },
    { key: 'buyer_name', label: 'Buyer', render: r => <span style={{ fontWeight: 600 }}>{r.buyer_name || r.buyer_id}</span> },
    { key: 'species', label: 'Species', render: r => <span style={{ textTransform: 'capitalize' }}>{r.species || '—'}</span> },
    { key: 'total_amount_kes', label: 'Amount', render: r => fmt(r.total_amount_kes) },
    { key: 'outstanding_kes', label: 'Outstanding', render: r => <span style={{ fontWeight: 700, color: color.warning }}>{fmt(r.outstanding_kes)}</span> },
    { key: 'due_date', label: 'Due Date', render: r => <span style={{ color: r.status === 'overdue' ? color.danger : color.textMuted }}>{r.due_date ? new Date(r.due_date).toLocaleDateString('en-KE') : '—'}</span> },
    { key: 'status', label: 'Status', render: r => <StatusBadge status={r.status} /> },
  ];

  const payablesColumns = [
    { key: 'supplier_name', label: 'Supplier', render: r => <span style={{ fontWeight: 600 }}>{r.supplier_name || r.fisher_name || r.supplier_id}</span> },
    { key: 'species', label: 'Species', render: r => <span style={{ textTransform: 'capitalize' }}>{r.species || '—'}</span> },
    { key: 'amount_kes', label: 'Amount', render: r => <span style={{ fontWeight: 700, color: color.success }}>{fmt(r.amount_kes || r.total_amount_kes)}</span> },
    { key: 'order_id', label: 'Order', render: r => <span style={{ fontSize: 12, color: color.textMuted }}>{r.order_id || '—'}</span> },
    { key: 'status', label: 'Status', render: () => <Badge tone="warning">PENDING</Badge> },
    { key: 'action', label: '', render: () => <Button size="sm" variant="primary">Pay Now</Button> },
  ];

  return (
    <Layout title="Settlement" subtitle="Receivables, payables and working capital">
      {loading ? (
        <div style={{ padding: 40, textAlign: 'center', color: color.textMuted }}>Loading settlement data...</div>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
            <StatCard label="Outstanding Receivables" value={fmt(rec.outstanding_kes)} icon={TrendingUp} sub={`Invoiced: ${fmt(rec.total_invoiced_kes)}`} />
            <StatCard label="Collected" value={fmt(rec.total_collected_kes)} icon={DollarSign} tone="success" />
            <StatCard label="Overdue" value={fmt(rec.overdue_kes)} icon={Clock} tone="danger" />
            <StatCard label="Pending Payables" value={fmt(pay.outstanding_kes)} icon={TrendingDown} sub={`Paid: ${fmt(pay.total_paid_suppliers)}`} />
          </div>

          {wc != null && (
            <div style={{
              background: color.ink, borderRadius: 14, padding: space(5), marginBottom: space(6), color: '#fff',
              display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12,
            }}>
              <div>
                <div style={{ fontSize: 12, opacity: 0.6, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Net Working Capital Position</div>
                <div style={{ fontFamily: font.display, fontSize: 32, fontWeight: 800, marginTop: 4, color: wc >= 0 ? '#5FD99A' : '#F57A90' }}>
                  KES {(wc || 0).toLocaleString()}
                </div>
              </div>
              <Button variant="secondary" size="sm" onClick={load} style={{ background: 'rgba(255,255,255,0.1)', borderColor: 'rgba(255,255,255,0.2)', color: '#fff' }}>
                <RefreshCw size={14} /> Refresh
              </Button>
            </div>
          )}

          <Tabs options={['Receivables', 'Supplier Payments']} value={tab} onChange={setTab} />

          {tab === 'Receivables' && (
            <Card padded={false}>
              <CardHeader title="Outstanding Receivables" />
              <DataTable
                columns={receivablesColumns}
                rows={receivables}
                rowKey={(r, i) => r.invoice_number || i}
                emptyMessage="No outstanding receivables. Receivables are created when orders are delivered on credit terms."
              />
            </Card>
          )}

          {tab === 'Supplier Payments' && (
            <Card padded={false}>
              <CardHeader title="Pending Supplier Payments" />
              <DataTable
                columns={payablesColumns}
                rows={pending}
                rowKey={(r, i) => r.order_id || i}
                emptyMessage="No pending supplier payments."
              />
            </Card>
          )}
        </>
      )}
    </Layout>
  );
}
