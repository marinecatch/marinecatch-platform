// src/pages/Dashboard.jsx
import { useEffect, useState } from 'react';
import Layout from '../components/Layout';
import { getPlatformSummary } from '../services/api';
import { Layers, Scale, Wallet, Package, Users, Fish } from 'lucide-react';
import { Card, CardHeader, StatCard, color, font, space } from '@marinecatch/design-system';

export default function Dashboard() {
  const [data, setData]     = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getPlatformSummary()
      .then(res => setData(res.data))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const p = data?.platform || {};
  const m = data?.market_intelligence || {};

  return (
    <Layout title="Dashboard" subtitle="MarineCatch Africa — Live Operations">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 48, color: color.textMuted, fontFamily: font.body }}>Loading...</div>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
            <StatCard label="Active Lots"     value={p.active_lots || 0} icon={Layers} tone="default" />
            <StatCard label="Available"       value={`${(p.available_kg || 0).toLocaleString()} kg`} icon={Scale} tone="success" />
            <StatCard label="Inventory Value" value={`KES ${(p.inventory_value_kes || 0).toLocaleString()}`} icon={Wallet} tone="accent" />
            <StatCard label="Total Orders"    value={p.total_orders || 0} icon={Package} tone="default" />
            <StatCard label="Active Users"    value={p.active_users || 0} icon={Users} tone="default" />
            <StatCard label="Species Traded"  value={p.species_traded || 0} icon={Fish} tone="success" />
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: space(5) }}>
            <Card>
              <CardHeader title="Market Intelligence" subtitle="BMU-sourced historical data" />
              <div style={{ fontSize: 13.5, color: color.text, lineHeight: 2.1 }}>
                <div>BMU Records: <strong>{m.bmu_records || 0}</strong></div>
                <div>Historical Volume: <strong>{(m.historical_kg || 0).toLocaleString()} kg</strong></div>
                <div>Historical Value: <strong>KES {(m.historical_value_kes || 0).toLocaleString()}</strong></div>
              </div>
              {m.data_source && (
                <div style={{ marginTop: space(3), fontSize: 11.5, color: color.textFaint }}>{m.data_source}</div>
              )}
            </Card>

            <Card>
              <CardHeader title="Launch Readiness" subtitle="Core platform milestones" />
              <div style={{ fontSize: 13.5, color: color.text, lineHeight: 2.1 }}>
                <div>✅ Fish can be listed</div>
                <div>✅ Fish can be ordered</div>
                <div>{p.total_orders > 0 ? '✅' : '⏳'} Fish can be paid for</div>
              </div>
              <div style={{ marginTop: space(3), fontSize: 11.5, color: color.textFaint }}>
                Launch target: 24th July 2026
              </div>
            </Card>
          </div>
        </>
      )}
    </Layout>
  );
}
