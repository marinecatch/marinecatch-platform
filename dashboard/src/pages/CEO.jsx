// src/pages/CEO.jsx
import { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, CartesianGrid } from 'recharts';
import { DollarSign, TrendingUp, Percent, Wallet, Users, Anchor, ShoppingBag } from 'lucide-react';
import Layout from '../components/Layout';
import { useAuth } from '../context/AuthContext';
import { getExecutiveSummary } from '../services/api';
import { Card, CardHeader, StatCard, DataTable, color, font, radius, space } from '@marinecatch/design-system';

const tooltipStyle = {
  background: color.surface, border: `1px solid ${color.border}`, borderRadius: radius.md,
  fontSize: 12.5, fontFamily: font.body, boxShadow: 'none',
};
const axisTick = { fontSize: 12, fontFamily: font.body, fill: color.textMuted };

export default function CEO() {
  const { user } = useAuth();
  const [data, setData]       = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState(null);

  useEffect(() => {
    getExecutiveSummary()
      .then(res => setData(res.data))
      .catch(err => setError(err.response?.status === 403
        ? 'Executive summary is restricted to CEO accounts.'
        : 'Could not load executive summary.'))
      .finally(() => setLoading(false));
  }, []);

  const fmt = (n) => `KES ${Math.round(n || 0).toLocaleString()}`;

  const buyerColumns = [
    { key: 'name', label: 'Buyer' },
    { key: 'order_count', label: 'Orders' },
    { key: 'total_spent_kes', label: 'Total Spent', render: r => <span style={{ color: color.success, fontWeight: 700 }}>{fmt(r.total_spent_kes)}</span> },
  ];
  const fisherColumns = [
    { key: 'name', label: 'Fisher' },
    { key: 'order_count', label: 'Orders' },
    { key: 'total_earned_kes', label: 'Total Earned', render: r => <span style={{ color: color.success, fontWeight: 700 }}>{fmt(r.total_earned_kes)}</span> },
  ];

  return (
    <Layout title="Executive Summary" subtitle={`MarineCatch Africa — Platform overview${user?.name ? ` · ${user.name}` : ''}`}>
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading executive summary...</div>
      ) : error ? (
        <Card style={{ borderColor: color.dangerBg, color: color.danger }}>{error}</Card>
      ) : (
        <>
          <div style={{ display: 'flex', gap: space(4), flexWrap: 'wrap', marginBottom: space(4) }}>
            <StatCard label="Gross Merchandise Value" value={fmt(data.gmv_kes)} icon={DollarSign} tone="accent" />
            <StatCard label="Revenue (paid orders)" value={fmt(data.revenue_kes)} icon={TrendingUp} tone="success" />
            <StatCard label="Platform Commission" value={fmt(data.platform_commission_kes)} icon={Percent} />
            <StatCard label="Fisher Payouts Owed" value={fmt(data.fisher_payouts_owed_kes)} icon={Wallet} tone="danger" />
          </div>

          <div style={{ display: 'flex', gap: space(4), flexWrap: 'wrap', marginBottom: space(6) }}>
            <StatCard label="Total Users" value={(data.total_users || 0).toLocaleString()} icon={Users} />
            <StatCard label="Total Fishers" value={(data.total_fishers || 0).toLocaleString()} icon={Anchor} />
            <StatCard label="Total Buyers" value={(data.total_buyers || 0).toLocaleString()} icon={ShoppingBag} />
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(380px, 1fr))', gap: space(5), marginBottom: space(5) }}>
            <Card padded={false}>
              <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
                <CardHeader title="Top Buyers by Spend" />
              </div>
              <DataTable columns={buyerColumns} rows={data.top_buyers || []} rowKey={r => r.buyer_id} emptyMessage="No paid orders yet." />
            </Card>

            <Card padded={false}>
              <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
                <CardHeader title="Top Fishers by Earnings" />
              </div>
              <DataTable columns={fisherColumns} rows={data.top_fishers || []} rowKey={r => r.fisher_id} emptyMessage="No paid orders yet." />
            </Card>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(380px, 1fr))', gap: space(5) }}>
            <Card>
              <CardHeader title="Revenue by Species" />
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={(data.species_mix || []).slice(0, 8)}>
                  <CartesianGrid strokeDasharray="3 3" stroke={color.border} vertical={false} />
                  <XAxis dataKey="species" tick={axisTick} axisLine={{ stroke: color.border }} tickLine={false} />
                  <YAxis tick={axisTick} axisLine={{ stroke: color.border }} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`KES ${v.toLocaleString()}`, 'Revenue']} />
                  <Bar dataKey="revenue_kes" fill={color.chart[0]} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Card>

            <Card>
              <CardHeader title="Revenue by Landing Site" />
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie data={(data.regional_mix || []).slice(0, 6)} dataKey="revenue_kes" nameKey="landing_site" cx="50%" cy="50%" outerRadius={90} label={(e) => e.landing_site}>
                    {(data.regional_mix || []).slice(0, 6).map((_, i) => <Cell key={i} fill={color.chart[i % color.chart.length]} />)}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`KES ${v.toLocaleString()}`, 'Revenue']} />
                </PieChart>
              </ResponsiveContainer>
            </Card>
          </div>
        </>
      )}
    </Layout>
  );
}
