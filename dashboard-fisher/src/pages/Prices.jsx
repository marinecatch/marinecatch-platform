// src/pages/Prices.jsx
import { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import Layout from '../components/Layout';
import { getPriceIntelligence } from '../services/api';
import { Card, CardHeader, DataTable, color, font, radius, space } from '@marinecatch/design-system';

const tooltipStyle = {
  background: color.surface, border: `1px solid ${color.border}`, borderRadius: radius.md,
  fontSize: 12.5, fontFamily: font.body, boxShadow: 'none',
};
const axisTick = { fontSize: 11, fontFamily: font.body, fill: color.textMuted };

export default function Prices() {
  const [data, setData]       = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getPriceIntelligence().then(r => setData(r.data)).catch(console.error).finally(() => setLoading(false));
  }, []);

  const platform = data?.platform_prices || [];
  const bmu      = data?.bmu_intelligence || [];

  const platformColumns = [
    { key: 'species', label: 'Species', render: s => <span style={{ fontWeight: 600 }}>{s.species}</span> },
    { key: 'platform_avg_kes', label: 'Avg Price/kg', render: s => <span style={{ fontWeight: 700, color: color.success }}>KES {s.platform_avg_kes}</span> },
    { key: 'platform_min_kes', label: 'Min', render: s => `KES ${s.platform_min_kes}` },
    { key: 'platform_max_kes', label: 'Max', render: s => `KES ${s.platform_max_kes}` },
    { key: 'available_kg', label: 'Available (kg)', render: s => `${s.available_kg}kg` },
    { key: 'active_lots', label: 'Active Lots' },
  ];

  const bmuColumns = [
    { key: 'species', label: 'Species', render: s => <span style={{ fontWeight: 600 }}>{s.species}</span> },
    { key: 'local_name', label: 'Local Name', render: s => s.local_name || '—' },
    { key: 'avg_kes', label: 'Avg KES/kg', render: s => `KES ${s.avg_kes}` },
    { key: 'min_kes', label: 'Min', render: s => `KES ${s.min_kes}` },
    { key: 'max_kes', label: 'Max', render: s => `KES ${s.max_kes}` },
  ];

  return (
    <Layout title="Market Prices" subtitle="Live platform prices and historical BMU reference prices, by species">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading price intelligence...</div>
      ) : (
        <>
          <Card style={{ marginBottom: space(5) }}>
            <CardHeader title="Live Platform Prices" subtitle="Avg KES/kg across currently available lots on the marketplace right now" />
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={platform}>
                <CartesianGrid strokeDasharray="3 3" stroke={color.border} vertical={false} />
                <XAxis dataKey="species" tick={axisTick} angle={-20} textAnchor="end" height={60} />
                <YAxis tick={axisTick} />
                <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`KES ${v}`, 'Avg price/kg']} />
                <Bar dataKey="platform_avg_kes" fill={color.chart[0]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Card>

          <Card style={{ marginBottom: space(5) }} padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
              <CardHeader title="Live Platform Prices — Detail" />
            </div>
            <DataTable columns={platformColumns} rows={platform} rowKey={s => s.species} emptyMessage="No lots currently available." />
          </Card>

          <Card padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
              <CardHeader title="Historical Reference Prices" subtitle="Kwale County BMU records 2024–2025 — useful for negotiating a fair price" />
            </div>
            <DataTable columns={bmuColumns} rows={bmu} rowKey={s => s.species} emptyMessage="No historical records." />
          </Card>
        </>
      )}
    </Layout>
  );
}
