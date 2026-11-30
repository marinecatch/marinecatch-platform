// src/pages/Orders.jsx
import { useEffect, useState } from 'react';
import { RefreshCw, Filter, Package, Clock, Loader, Wallet } from 'lucide-react';
import Layout from '../components/Layout';
import { getOrders, updateOrderStatus } from '../services/api';
import { Card, StatCard, Badge, Button, DataTable, color, space, inputStyle } from '@marinecatch/design-system';

const STATUS_FLOW = ['pending_payment', 'confirmed', 'processing', 'dispatched', 'delivered', 'completed'];

const STATUS_LABELS = {
  pending_payment: 'Pending Payment',
  confirmed: 'Confirmed',
  processing: 'Processing',
  dispatched: 'Dispatched',
  delivered: 'Delivered',
  completed: 'Completed',
  cancelled: 'Cancelled',
};

const PAY_TONE = { paid: 'success', unpaid: 'danger', pending_payment: 'warning' };

const StatusTimeline = ({ currentStatus }) => {
  const idx = STATUS_FLOW.indexOf(currentStatus);
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexWrap: 'wrap', margin: '4px 0' }}>
      {STATUS_FLOW.map((s, i) => (
        <div key={s} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <div style={{
            width: 10, height: 10, borderRadius: '50%',
            background: i <= idx ? color.primary : color.border,
            border: i === idx ? `2px solid ${color.primary}` : 'none',
            flexShrink: 0,
          }} title={STATUS_LABELS[s]} />
          {i < STATUS_FLOW.length - 1 && (
            <div style={{ width: 16, height: 2, background: i < idx ? color.primary : color.border }} />
          )}
        </div>
      ))}
      <span style={{ fontSize: 11, color: color.textFaint, marginLeft: 4 }}>{STATUS_LABELS[currentStatus] || currentStatus}</span>
    </div>
  );
};

export default function Orders() {
  const [orders, setOrders]     = useState([]);
  const [loading, setLoading]   = useState(true);
  const [filter, setFilter]     = useState('');
  const [updating, setUpdating] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await getOrders();
      setOrders(res.data?.orders || res.data || []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const filtered = filter ? orders.filter(o => o.status === filter) : orders;

  const handleStatusUpdate = async (orderId, newStatus) => {
    setUpdating(orderId);
    try {
      await updateOrderStatus(orderId, newStatus);
      await load();
    } catch (e) {
      alert('Failed to update order status. Please try again.');
    } finally {
      setUpdating(null);
    }
  };

  const getNextStatus = (current) => {
    const idx = STATUS_FLOW.indexOf(current);
    if (idx === -1 || idx >= STATUS_FLOW.length - 1) return null;
    return STATUS_FLOW[idx + 1];
  };

  const totalRevenue = orders
    .filter(o => o.payment_status === 'paid')
    .reduce((s, o) => s + (o.total_buyer_pays_kes || 0), 0);

  const columns = [
    { key: 'order_number', label: 'Order', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.order_number}</span> },
    { key: 'species', label: 'Species', render: r => <span style={{ fontWeight: 600, textTransform: 'capitalize' }}>{r.species}</span> },
    { key: 'quantity_kg', label: 'Qty', render: r => `${r.quantity_kg} kg` },
    { key: 'total_buyer_pays_kes', label: 'Total', render: r => <span style={{ fontWeight: 700, color: color.success }}>KES {(r.total_buyer_pays_kes || 0).toLocaleString()}</span> },
    { key: 'buyer_name', label: 'Buyer', render: r => r.buyer_name || r.buyer_id },
    { key: 'payment_status', label: 'Payment', render: r => <Badge tone={PAY_TONE[r.payment_status] || 'neutral'}>{(r.payment_status || '').replace(/_/g, ' ')}</Badge> },
    { key: 'status', label: 'Progress', width: 220, render: r => <StatusTimeline currentStatus={r.status} /> },
    { key: 'action', label: '', render: r => {
      const nextStatus = getNextStatus(r.status);
      const isUpdating = updating === r.id;
      return nextStatus && r.status !== 'cancelled' ? (
        <Button size="sm" disabled={isUpdating} onClick={() => handleStatusUpdate(r.id, nextStatus)}>
          {isUpdating ? '...' : `Mark ${STATUS_LABELS[nextStatus]}`}
        </Button>
      ) : (
        <span style={{ fontSize: 12, color: color.textFaint }}>
          {r.status === 'completed' ? 'Complete' : r.status === 'cancelled' ? 'Cancelled' : '—'}
        </span>
      );
    } },
  ];

  return (
    <Layout title="Orders" subtitle="All seafood orders across all channels">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
        <StatCard label="Total Orders" value={orders.length} icon={Package} />
        <StatCard label="Pending Payment" value={orders.filter(o => o.payment_status === 'unpaid' || o.payment_status === 'pending_payment').length} icon={Clock} tone="danger" />
        <StatCard label="In Progress" value={orders.filter(o => ['confirmed', 'processing', 'dispatched'].includes(o.status)).length} icon={Loader} />
        <StatCard label="Revenue (KES)" value={`KES ${Math.round(totalRevenue).toLocaleString()}`} icon={Wallet} tone="success" />
      </div>

      <Card style={{ marginBottom: space(4), display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        <Filter size={15} color={color.textFaint} />
        <select value={filter} onChange={e => setFilter(e.target.value)} style={{ ...inputStyle, width: 'auto', padding: '7px 12px' }}>
          <option value="">All Orders</option>
          {Object.entries(STATUS_LABELS).map(([val, label]) => <option key={val} value={val}>{label}</option>)}
        </select>
        <Button variant="ghost" size="sm" onClick={load} style={{ marginLeft: 'auto' }}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </Card>

      <Card padded={false}>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: color.textMuted }}>Loading orders...</div>
        ) : (
          <DataTable columns={columns} rows={filtered} rowKey={r => r.id} emptyMessage="No orders found." />
        )}
      </Card>
    </Layout>
  );
}
