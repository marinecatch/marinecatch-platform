// src/pages/Analytics.jsx
import { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, LineChart, Line, CartesianGrid, Legend } from 'recharts';
import Layout from '../components/Layout';
import { getSpeciesSummary, getMonthlyTrends } from '../services/api';
import { Card, CardHeader, Badge, DataTable, color, font, radius, space } from '@marinecatch/design-system';

const tooltipStyle = { background: color.surface, border: `1px solid ${color.border}`, borderRadius: radius.md, fontSize: 12.5, fontFamily: font.body };
const axisTick = { fontSize: 12, fontFamily: font.body, fill: color.textMuted };
const CATEGORY_TONE = { pelagic: 'info', demersal: 'success' };

export default function Analytics() {
  const [species, setSpecies]   = useState([]);
  const [trends, setTrends]     = useState([]);
  const [loading, setLoading]   = useState(true);

  useEffect(() => {
    Promise.all([
      getSpeciesSummary({ year: 2025 }),
      getMonthlyTrends({ year: 2025 }),
    ]).then(([s, t]) => {
      setSpecies(s.data.species || []);
      setTrends(t.data.trends || []);
    }).catch(console.error)
    .finally(() => setLoading(false));
  }, []);

  const topSpecies = species.slice(0, 8).map(s => ({
    name: s.local_name || s.species,
    kg:   Math.round(s.total_kg),
    value: Math.round((s.total_value_kes || 0) / 1000),
  }));

  const monthNames = { 1:'Jan',2:'Feb',3:'Mar',4:'Apr',5:'May',6:'Jun',7:'Jul',8:'Aug',9:'Sep',10:'Oct',11:'Nov',12:'Dec' };
  const trendData = trends.map(t => ({
    month: monthNames[t.month] || t.month,
    kg:    Math.round(t.total_kg),
    value: Math.round((t.total_value_kes || 0) / 1000),
  }));

  const speciesColumns = [
    { key: 'species', label: 'Species' },
    { key: 'local_name', label: 'Local Name' },
    { key: 'category', label: 'Category', render: r => <Badge tone={CATEGORY_TONE[r.category] || 'warning'}>{r.category}</Badge> },
    { key: 'total_kg', label: 'Total (kg)', render: r => `${(r.total_kg || 0).toLocaleString()} kg` },
    { key: 'total_value_kes', label: 'Value (KES)', render: r => `KES ${(r.total_value_kes || 0).toLocaleString()}` },
    { key: 'avg_price_per_kg', label: 'Avg Price/kg', render: r => <span style={{ color: color.success, fontWeight: 700 }}>KES {(r.avg_price_per_kg || 0).toLocaleString()}</span> },
  ];

  return (
    <Layout title="Analytics" subtitle="Kibuyuni BMU Fisheries Intelligence 2025">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading analytics...</div>
      ) : (
        <>
          <Card style={{ marginBottom: space(5) }}>
            <CardHeader title="Top Species by Volume (kg) — Kibuyuni 2025" subtitle="Source: Kibuyuni BMU — Kenya Fisheries Service" />
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={topSpecies}>
                <CartesianGrid strokeDasharray="3 3" stroke={color.border} vertical={false} />
                <XAxis dataKey="name" tick={axisTick} axisLine={{ stroke: color.border }} tickLine={false} />
                <YAxis tick={axisTick} axisLine={{ stroke: color.border }} tickLine={false} />
                <Tooltip contentStyle={tooltipStyle} formatter={(val) => [`${val.toLocaleString()}kg`, 'Volume']} />
                <Bar dataKey="kg" fill={color.chart[0]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Card>

          <Card style={{ marginBottom: space(5) }}>
            <CardHeader title="Monthly Catch Trends 2025" subtitle="Volume (kg) and Value (KES thousands)" />
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" stroke={color.border} />
                <XAxis dataKey="month" tick={axisTick} axisLine={{ stroke: color.border }} tickLine={false} />
                <YAxis yAxisId="left" tick={axisTick} axisLine={{ stroke: color.border }} tickLine={false} />
                <YAxis yAxisId="right" orientation="right" tick={axisTick} axisLine={{ stroke: color.border }} tickLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 12.5, fontFamily: font.body }} />
                <Line yAxisId="left"  type="monotone" dataKey="kg"    stroke={color.chart[0]} strokeWidth={2} dot={{ r: 4 }} name="Volume (kg)" />
                <Line yAxisId="right" type="monotone" dataKey="value" stroke={color.chart[1]} strokeWidth={2} dot={{ r: 4 }} name="Value (KES 000)" />
              </LineChart>
            </ResponsiveContainer>
          </Card>

          <Card padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
              <CardHeader title="Species Intelligence Table" />
            </div>
            <DataTable columns={speciesColumns} rows={species} emptyMessage="No species data yet." />
          </Card>
        </>
      )}
    </Layout>
  );
}
