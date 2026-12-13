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

  const platformColumns = [
    { key: 'species', label: 'Species', render: r => <span style={{ fontWeight: 600, textTransform: 'capitalize' }}>{r.species}</span> },
    { key: 'platform_avg_kes', label: 'Avg Price/kg', render: r => <span style={{ fontWeight: 700, color: color.success }}>KES {r.platform_avg_kes}</span> },
    { key: 'platform_min_kes', label: 'Min', render: r => `KES ${r.platform_min_kes}` },
    { key: 'platform_max_kes', label: 'Max', render: r => `KES ${r.platform_max_kes}` },
    { key: 'available_kg', label: 'Available (kg)', render: r => `${r.available_kg}kg` },
    { key: 'active_lots', label: 'Active Lots' },
  ];

  return (
    <Layout title="Market Prices" subtitle="Live platform prices by species, across the marketplace right now">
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
        </>
      )}
    </Layout>
  );
}
