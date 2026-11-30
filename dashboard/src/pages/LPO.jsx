// src/pages/LPO.jsx
import { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import Layout from '../components/Layout';
import { getLpos, getLpo, getPendingLpoRequests, fulfillLpoRequestItem, rejectLpoRequest } from '../services/api';
import { Card, CardHeader, Badge, Button, Tabs, DataTable, inputStyle, color, space, font } from '@marinecatch/design-system';

export default function LPO() {
  const [tab, setTab]         = useState('Orders');
  const [orders, setOrders]   = useState([]);
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch]   = useState('');
  const [detail, setDetail]   = useState(null);
  const [detailErr, setDetailErr] = useState(null);

  const load = () => {
    setLoading(true);
    Promise.all([
      getLpos().then(r => Array.isArray(r.data) ? r.data : (r.data.orders || [])).catch(() => []),
      getPendingLpoRequests().then(r => r.data.requests || []).catch(() => []),
    ]).then(([o, r]) => { setOrders(o); setRequests(r); }).finally(() => setLoading(false));
  };

  useEffect(load, []);

  const fulfillItem = async (itemId) => {
    const lotId = window.prompt('Enter the inventory lot ID to assign to this line item:');
    if (!lotId) return;
    try {
      await fulfillLpoRequestItem(itemId, parseInt(lotId, 10));
      load();
    } catch (e) {
      alert(e.response?.data?.detail || 'Could not fulfill this item — check the lot ID and available quantity.');
    }
  };

  const rejectRequest = async (requestId) => {
    const reason = window.prompt('Reason for rejecting this LPO request:');
    if (!reason) return;
    try {
      await rejectLpoRequest(requestId, reason);
      load();
    } catch {
      alert('Could not reject this request.');
    }
  };

  const lookup = async () => {
    if (!search.trim()) return;
    setDetailErr(null);
    setDetail(null);
    try {
      const r = await getLpo(search.trim());
      setDetail(r.data);
    } catch (e) {
      setDetailErr(e.response?.data?.detail || 'LPO reference not found.');
    }
  };

  const orderColumns = [
    { key: 'lpo_reference', label: 'LPO Ref', render: r => <span style={{ fontWeight: 600, color: color.ink }}>{r.lpo_reference}</span> },
    { key: 'buyer_name', label: 'Buyer', render: r => r.buyer_name || '—' },
    { key: 'species', label: 'Species', render: r => <span style={{ textTransform: 'capitalize' }}>{r.species}</span> },
    { key: 'quantity_kg', label: 'Quantity', render: r => `${r.quantity_kg} kg` },
    { key: 'total_kes', label: 'Total', render: r => <span style={{ fontWeight: 700 }}>KES {(r.total_kes || 0).toLocaleString()}</span> },
    { key: 'payment_terms_days', label: 'Terms', render: r => `${r.payment_terms_days}d` },
    { key: 'status', label: 'Status', render: r => <Badge tone="info">{r.status}</Badge> },
    { key: 'created_at', label: 'Date', render: r => r.created_at ? new Date(r.created_at).toLocaleDateString() : '—' },
  ];

  const tabLabel = `Pending Requests${requests.length ? ` (${requests.length})` : ''}`;

  return (
    <Layout title="LPO Orders" subtitle="Institutional buyer Local Purchase Orders">
      <Card style={{ marginBottom: space(5) }}>
        <CardHeader title="Find Order by LPO Reference" />
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && lookup()}
            placeholder="e.g. LPO-2026-0042"
            style={{ ...inputStyle, flex: 1 }}
          />
          <Button onClick={lookup}><Search size={14} /> Search</Button>
        </div>
        {detailErr && <div style={{ marginTop: 12, color: color.danger, fontSize: 13 }}>{detailErr}</div>}
        {detail && (
          <div style={{
            marginTop: space(4), padding: space(4), background: color.surfaceSunken, borderRadius: 8,
            fontSize: 13, display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: space(3),
          }}>
            {[
              ['Order ID', detail.order_id], ['LPO Ref', detail.lpo_reference], ['Species', detail.species],
              ['Quantity', `${detail.quantity_kg}kg`], ['Total', `KES ${(detail.total_kes || 0).toLocaleString()}`],
              ['Payment Terms', `${detail.payment_terms_days} days`], ['Status', detail.status],
              ['Delivery Address', detail.delivery_address || '—'],
              ['Created', detail.created_at ? new Date(detail.created_at).toLocaleString() : '—'],
            ].map(([label, value]) => (
              <div key={label}>
                <div style={{ fontWeight: 700, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.04em', color: color.textFaint, marginBottom: 2 }}>{label}</div>
                <div>{value}</div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Tabs options={['Orders', tabLabel]} value={tab === 'Requests' ? tabLabel : tab} onChange={v => setTab(v === tabLabel ? 'Requests' : v)} />

      {loading ? (
        <div style={{ textAlign: 'center', padding: 24, color: color.textMuted }}>Loading...</div>
      ) : tab === 'Orders' ? (
        <Card padded={false}>
          <DataTable columns={orderColumns} rows={orders} rowKey={r => r.order_id} emptyMessage="No LPO orders yet." />
        </Card>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: space(4) }}>
          {requests.map(r => (
            <Card key={r.id}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: space(4), gap: 12, flexWrap: 'wrap' }}>
                <div>
                  <div style={{ fontFamily: font.display, fontWeight: 700, color: color.ink }}>{r.lpo_reference} — {r.buyer_name}</div>
                  <div style={{ fontSize: 12, color: color.textMuted, marginTop: 2 }}>
                    {r.procurement_officer && `${r.procurement_officer} · `}
                    {r.payment_terms_days}d terms
                    {r.expected_fulfillment_date && ` · needed by ${r.expected_fulfillment_date}`}
                  </div>
                </div>
                <Button variant="danger" size="sm" onClick={() => rejectRequest(r.id)} style={{ height: 'fit-content' }}>
                  Reject Request
                </Button>
              </div>
              <DataTable
                rowKey={it => it.id}
                rows={r.items}
                emptyMessage="No line items."
                columns={[
                  { key: 'species', label: 'Species', render: it => <span style={{ fontWeight: 600, textTransform: 'capitalize' }}>{it.species}</span> },
                  { key: 'quantity_kg', label: 'Quantity', render: it => `${it.quantity_kg} kg` },
                  { key: 'notes', label: 'Notes', render: it => it.notes || '—' },
                  { key: 'fulfilled', label: 'Status', render: it => it.fulfilled_lot_id
                    ? <Badge tone="success">Fulfilled → Order #{it.resulting_order_id}</Badge>
                    : <Badge tone="warning">Awaiting lot</Badge> },
                  { key: 'action', label: '', render: it => !it.fulfilled_lot_id && (
                    <Button size="sm" onClick={() => fulfillItem(it.id)}>Assign Lot</Button>
                  ) },
                ]}
              />
              {r.delivery_address && <div style={{ fontSize: 12, color: color.textMuted, marginTop: space(3) }}>Deliver to: {r.delivery_address}</div>}
              {r.notes && <div style={{ fontSize: 12, color: color.textMuted, marginTop: 4 }}>Notes: {r.notes}</div>}
            </Card>
          ))}
          {requests.length === 0 && (
            <Card style={{ color: color.textFaint, textAlign: 'center' }}>No pending LPO requests.</Card>
          )}
        </div>
      )}
    </Layout>
  );
}
