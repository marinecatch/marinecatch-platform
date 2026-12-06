// src/pages/Orders.jsx
import { useEffect, useState } from 'react';
import Layout from '../components/Layout';
import { getMyOrders, cancelOrder, getOrderPayment } from '../services/api';
import { Card, StatusBadge, Button, inputStyle, color, font, space, radius } from '@marinecatch/design-system';

const STATUSES = ['pending', 'paid', 'confirmed', 'delivered', 'cancelled', 'expired', 'processing'];

export default function Orders() {
  const [orders, setOrders]     = useState([]);
  const [filter, setFilter]     = useState('');
  const [loading, setLoading]   = useState(true);
  const [expanded, setExpanded] = useState(null);
  const [payment, setPayment]   = useState(null);

  const load = () => {
    setLoading(true);
    getMyOrders(filter ? { status: filter } : {}).then(r => setOrders(r.data.orders || [])).catch(console.error).finally(() => setLoading(false));
  };

  useEffect(load, [filter]);

  const toggleExpand = async (orderId) => {
    if (expanded === orderId) { setExpanded(null); return; }
    setExpanded(orderId);
    setPayment(null);
    try {
      const r = await getOrderPayment(orderId);
      setPayment(r.data);
    } catch { setPayment(null); }
  };

  const cancel = async (orderId) => {
    if (!window.confirm('Cancel this order?')) return;
    try { await cancelOrder(orderId); load(); } catch (e) { alert(e.response?.data?.detail || 'Could not cancel order.'); }
  };

  return (
    <Layout title="My Orders" subtitle="Your order history and payment status">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: space(4) }}>
        <select value={filter} onChange={e => setFilter(e.target.value)} style={{ ...inputStyle, width: 'auto' }}>
          <option value="">All statuses</option>
          {STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading orders...</div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: space(3) }}>
          {orders.map(o => (
            <Card key={o.order_id} padded={false}>
              <div onClick={() => toggleExpand(o.order_id)} style={{ padding: space(4), cursor: 'pointer', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <div>
                  <div style={{ fontWeight: 600, color: color.ink, textTransform: 'capitalize' }}>{o.species} — {o.quantity_kg}kg</div>
                  <div style={{ fontSize: 12, color: color.textMuted, marginTop: 2 }}>Order #{o.order_id} · {o.landing_site} · {new Date(o.created_at).toLocaleDateString()}</div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <span style={{ fontWeight: 700, color: color.success, fontFamily: font.display }}>KES {o.total_kes.toLocaleString()}</span>
                  <StatusBadge status={o.status} />
                </div>
              </div>
              {expanded === o.order_id && (
                <div style={{ padding: `0 ${space(4)} ${space(4)}`, borderTop: `1px solid ${color.border}`, fontSize: 13 }}>
                  {payment ? (
                    <div style={{ marginTop: space(3), color: color.textMuted }}>
                      Payment: <b style={{ color: color.text }}>{payment.payment_status}</b>{payment.payment_method && <> via {payment.payment_method}</>}
                      {payment.mpesa_receipt && <> · Receipt {payment.mpesa_receipt}</>}
                    </div>
                  ) : (
                    <div style={{ marginTop: space(3), color: color.textFaint }}>No payment record yet.</div>
                  )}
                  {o.status === 'pending' && (
                    <Button variant="danger" size="sm" onClick={() => cancel(o.order_id)} style={{ marginTop: space(3) }}>
                      Cancel Order
                    </Button>
                  )}
                </div>
              )}
            </Card>
          ))}
          {orders.length === 0 && (
            <div style={{
              background: color.surface, borderRadius: radius.lg, padding: 40, textAlign: 'center',
              color: color.textFaint, border: `1px solid ${color.border}`,
            }}>
              No orders yet — visit the Marketplace to place your first order.
            </div>
          )}
        </div>
      )}
    </Layout>
  );
}
