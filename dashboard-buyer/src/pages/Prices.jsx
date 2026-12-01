// src/pages/Prices.jsx
import { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import Layout from '../components/Layout';
import { getPriceIntelligence } from '../services/api';
import { Card, CardHeader, DataTable, color, font } from '@marinecatch/design-system';

export default function Prices() {
  const [data, setData]       = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getPriceIntelligence().then(r => setData(r.data)).catch(console.error).finally(() => setLoading(false));
  }, []);

  const platform = data?.platform_prices || [];
  const bmu      = data?.bmu_intelligence || [];

  const platformColumns = [
    { key: 'species', label: 'Species', render: r => <span style={{ fontWeight: 600, textTransform: 'capitalize' }}>{r.species}</span> },
    { key: 'platform_avg_kes', label: 'Avg Price/kg', render: r => <span style={{ fontWeight: 700, color: color.success }}>KES {r.platform_avg_kes}</span> },
    { key: 'platform_min_kes', label: 'Min', render: r => `KES ${r.platform_min_kes}` },
    { key: 'platform_max_kes', label: 'Max', render: r => `KES ${r.platform_max_kes}` },
    { key: 'available_kg', label: 'Available (kg)', render: r => `${r.available_kg}kg` },
    { key: 'active_lots', label: 'Active Lots' },
  ];

  const bmuColumns = [
    { key: 'species', label: 'Species', render: r => <span style={{ fontWeight: 600, textTransform: 'capitalize' }}>{r.species}</span> },
    { key: 'local_name', label: 'Local Name', render: r => <span style={{ color: color.textMuted }}>{r.local_name || '—'}</span> },
    { key: 'avg_kes', label: 'Avg KES/kg', render: r => `KES ${r.avg_kes}` },
    { key: 'min_kes', label: 'Min', render: r => `KES ${r.min_kes}` },
    { key: 'max_kes', label: 'Max', render: r => `KES ${r.max_kes}` },
  ];

  return (
    <Layout title="Market Prices" subtitle="Live platform prices and historical BMU reference prices, by species — negotiate with confidence">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading price intelligence...</div>
      ) : (
        <>
          <Card style={{ marginBottom: 20 }}>
            <CardHeader title="Live Platform Prices — Avg KES/kg" subtitle="Across currently available lots on the marketplace right now" />
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={platform}>
                <CartesianGrid strokeDasharray="3 3" stroke={color.border} vertical={false} />
                <XAxis dataKey="species" tick={{ fontSize: 11, fontFamily: font.body }} angle={-20} textAnchor="end" height={60} stroke={color.textFaint} />
                <YAxis tick={{ fontSize: 11, fontFamily: font.body }} stroke={color.textFaint} />
                <Tooltip
                  formatter={(v) => [`KES ${v}`, 'Avg price/kg']}
                  contentStyle={{ background: color.surface, border: `1px solid ${color.border}`, borderRadius: 10, fontSize: 12.5, fontFamily: font.body }}
                />
                <Bar dataKey="platform_avg_kes" fill={color.chart[0]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Card>

          <Card style={{ marginBottom: 20 }} padded={false}>
            <div style={{ padding: '20px 20px 0' }}>
              <CardHeader title="Live Platform Prices — Detail" />
            </div>
            <DataTable columns={platformColumns} rows={platform} rowKey={r => r.species} emptyMessage="No lots currently available." />
          </Card>

          <Card padded={false}>
            <div style={{ padding: '20px 20px 0' }}>
              <CardHeader title="Historical Reference Prices (BMU Records)" subtitle="Kwale County BMU records 2024–2025 — useful for negotiating a fair price" />
            </div>
            <DataTable columns={bmuColumns} rows={bmu} rowKey={r => r.species} emptyMessage="No historical records." />
          </Card>
        </>
      )}
    </Layout>
  );
}
