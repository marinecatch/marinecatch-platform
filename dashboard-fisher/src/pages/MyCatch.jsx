// src/pages/MyCatch.jsx
import { useEffect, useState } from 'react';
import { Layers, Scale, Wallet } from 'lucide-react';
import Layout from '../components/Layout';
import { getMyLots } from '../services/api';
import { Card, StatCard, StatusBadge, DataTable, color, space } from '@marinecatch/design-system';

export default function MyCatch() {
  const [data, setData]       = useState(null);
  const [includeSold, setIncludeSold] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    getMyLots(includeSold).then(r => setData(r.data)).catch(console.error).finally(() => setLoading(false));
  }, [includeSold]);

  const columns = [
    { key: 'lot_number', label: 'Lot #', render: l => <span style={{ fontWeight: 600 }}>{l.lot_number}</span> },
    { key: 'species', label: 'Species' },
    { key: 'weight_kg', label: 'Weight', render: l => `${l.weight_kg}kg` },
    { key: 'available_kg', label: 'Available', render: l => `${l.available_kg}kg` },
    { key: 'selling_price_per_kg', label: 'Price/kg', render: l => `KES ${l.selling_price_per_kg}` },
    { key: 'lot_status', label: 'Status', render: l => <StatusBadge status={l.lot_status} /> },
    { key: 'catch_date', label: 'Catch Date', render: l => l.catch_date ? new Date(l.catch_date).toLocaleDateString() : '—' },
    { key: 'estimated_expiry', label: 'Est. Expiry', render: l => l.estimated_expiry ? new Date(l.estimated_expiry).toLocaleDateString() : '—' },
  ];

  return (
    <Layout title="My Catch" subtitle="Lots you've listed on the marketplace">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading your lots...</div>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
            <StatCard label="Total Lots" value={data.total_lots} icon={Layers} />
            <StatCard label="Available" value={`${data.total_available_kg}kg`} icon={Scale} />
            <StatCard label="Value Available" value={`KES ${data.total_value_kes.toLocaleString()}`} icon={Wallet} tone="success" />
          </div>

          <Card padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0`, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ fontWeight: 700, color: color.ink, marginBottom: space(4) }}>Your Lots</div>
              <label style={{ fontSize: 13, color: color.textMuted, display: 'flex', alignItems: 'center', gap: 6, marginBottom: space(4) }}>
                <input type="checkbox" checked={includeSold} onChange={e => setIncludeSold(e.target.checked)} />
                Include sold lots
              </label>
            </div>
            <DataTable columns={columns} rows={data.lots} rowKey={l => l.id} emptyMessage='No lots listed yet — use "Log Catch" to add your first one.' />
          </Card>
        </>
      )}
    </Layout>
  );
}
