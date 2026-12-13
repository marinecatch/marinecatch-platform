// src/pages/Prices.jsx
import { useEffect, useState } from 'react';
import Layout from '../components/Layout';
import { getPriceIntelligence } from '../services/api';
import { Card, CardHeader, DataTable, color, space } from '@marinecatch/design-system';

export default function Prices() {
  const [data, setData]       = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getPriceIntelligence().then(r => setData(r.data)).catch(console.error).finally(() => setLoading(false));
  }, []);

  const bmu = data?.bmu_intelligence || [];

  const bmuColumns = [
    { key: 'species', label: 'Species', render: s => <span style={{ fontWeight: 600 }}>{s.species}</span> },
    { key: 'local_name', label: 'Local Name', render: s => s.local_name || '—' },
    { key: 'avg_kes', label: 'Avg KES/kg', render: s => `KES ${s.avg_kes}` },
    { key: 'min_kes', label: 'Min', render: s => `KES ${s.min_kes}` },
    { key: 'max_kes', label: 'Max', render: s => `KES ${s.max_kes}` },
  ];

  return (
    <Layout title="Market Prices" subtitle="Historical BMU reference prices, by species">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading price intelligence...</div>
      ) : (
        <Card padded={false}>
          <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
            <CardHeader title="Historical Reference Prices" subtitle="Kwale County BMU records 2024–2025 — useful for negotiating a fair price" />
          </div>
          <DataTable columns={bmuColumns} rows={bmu} rowKey={s => s.species} emptyMessage="No historical records." />
        </Card>
      )}
    </Layout>
  );
}
