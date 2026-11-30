// src/pages/Sales.jsx
import { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, LineChart, Line, CartesianGrid } from 'recharts';
import { Users, UserCheck, ShoppingBag, Package, UserPlus, UserX } from 'lucide-react';
import Layout from '../components/Layout';
import {
  getSalesOverview, getPipelineSummary, getLeadsByRole, getLeadSources, getLeadsTimeline, getRecentLeads,
} from '../services/api';
import { Card, CardHeader, StatCard, Badge, DataTable, inputStyle, color, space, font } from '@marinecatch/design-system';

const FUNNEL_LABELS = { new: 'New', contacted: 'Contacted', qualified: 'Qualified', converted: 'Converted', not_interested: 'Not Interested' };
const STATUS_TONE = { new: 'info', contacted: 'warning', qualified: 'accent', converted: 'success', not_interested: 'danger' };

const chartTooltipStyle = {
  contentStyle: { background: color.surface, border: `1px solid ${color.border}`, borderRadius: 10, fontSize: 12.5, fontFamily: font.body },
};

export default function Sales() {
  const [overview, setOverview]   = useState(null);
  const [pipeline, setPipeline]   = useState(null);
  const [byRole, setByRole]       = useState({});
  const [sources, setSources]     = useState({ sources_total: {}, sources_converted: {} });
  const [timeline, setTimeline]   = useState({});
  const [leads, setLeads]         = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading]     = useState(true);

  useEffect(() => {
    Promise.all([
      getSalesOverview(), getPipelineSummary(), getLeadsByRole(), getLeadSources(), getLeadsTimeline({ days: 30 }),
    ]).then(([o, p, r, s, t]) => {
      setOverview(o.data);
      setPipeline(p.data);
      setByRole(r.data.breakdown || {});
      setSources(s.data);
      setTimeline(t.data.daily_counts || {});
    }).catch(console.error).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    getRecentLeads(statusFilter ? { status: statusFilter, limit: 30 } : { limit: 30 })
      .then(r => setLeads(r.data.leads || []))
      .catch(console.error);
  }, [statusFilter]);

  const funnelData = pipeline ? Object.entries(pipeline.funnel).map(([k, v]) => ({ name: FUNNEL_LABELS[k] || k, count: v })) : [];
  const timelineData = Object.entries(timeline).sort().map(([day, count]) => ({ day: day.slice(5), count }));
  const roleData = Object.entries(byRole).map(([k, v]) => ({ name: k, count: v }));

  const sourceColumns = [
    { key: 'source', label: 'Source', render: r => <span style={{ fontWeight: 600 }}>{r.source}</span> },
    { key: 'total', label: 'Total' },
    { key: 'converted', label: 'Converted', render: r => <span style={{ color: color.success, fontWeight: 600 }}>{r.converted}</span> },
  ];
  const sourceRows = Object.keys(sources.sources_total || {}).map(src => ({
    source: src, total: sources.sources_total[src], converted: sources.sources_converted[src] || 0,
  }));

  const leadColumns = [
    { key: 'name', label: 'Name', render: r => <span style={{ fontWeight: 600, color: color.ink }}>{r.name}</span> },
    { key: 'phone', label: 'Phone' },
    { key: 'location', label: 'Location', render: r => r.location || '—' },
    { key: 'interest', label: 'Interest', render: r => r.interest || '—' },
    { key: 'utm_source', label: 'Source', render: r => r.utm_source || 'direct' },
    { key: 'lead_status', label: 'Status', render: r => <Badge tone={STATUS_TONE[r.lead_status] || 'neutral'}>{FUNNEL_LABELS[r.lead_status] || r.lead_status}</Badge> },
    { key: 'assigned_to', label: 'Assigned', render: r => r.assigned_to || '—' },
  ];

  return (
    <Layout title="Sales & CRM" subtitle="Lead pipeline, source attribution & conversion">
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading sales data...</div>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
            <StatCard label="Total Leads" value={overview.total_leads} icon={Users} />
            <StatCard label="Converted" value={overview.total_converted} icon={UserCheck} tone="success" />
            <StatCard label="Active Buyers" value={overview.total_active_buyers} icon={ShoppingBag} />
            <StatCard label="Total Orders" value={overview.total_orders} icon={Package} />
            <StatCard label="New This Week" value={overview.leads_this_week} icon={UserPlus} tone="accent" />
            <StatCard label="Unassigned" value={overview.unassigned_leads} icon={UserX} tone="danger" />
          </div>

          {pipeline && (
            <Card style={{ marginBottom: space(5) }}>
              <CardHeader title="Conversion Funnel" subtitle={`${pipeline.total_leads} total leads · ${pipeline.conversion_rate}% conversion rate`} />
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={funnelData}>
                  <CartesianGrid strokeDasharray="3 3" stroke={color.border} vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 12, fontFamily: font.body }} stroke={color.textFaint} />
                  <YAxis tick={{ fontSize: 12, fontFamily: font.body }} stroke={color.textFaint} allowDecimals={false} />
                  <Tooltip {...chartTooltipStyle} />
                  <Bar dataKey="count" fill={color.chart[0]} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          )}

          <div style={{ display: 'flex', gap: space(5), flexWrap: 'wrap', marginBottom: space(5) }}>
            <Card style={{ flex: '1 1 420px' }}>
              <CardHeader title="Leads by Role" />
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={roleData} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke={color.border} horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 12, fontFamily: font.body }} stroke={color.textFaint} allowDecimals={false} />
                  <YAxis type="category" dataKey="name" tick={{ fontSize: 12, fontFamily: font.body }} stroke={color.textFaint} width={90} />
                  <Tooltip {...chartTooltipStyle} />
                  <Bar dataKey="count" fill={color.chart[2]} radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Card>

            <Card style={{ flex: '1 1 420px' }}>
              <CardHeader title="New Leads" subtitle="Last 30 days" />
              <ResponsiveContainer width="100%" height={220}>
                <LineChart data={timelineData}>
                  <CartesianGrid strokeDasharray="3 3" stroke={color.border} />
                  <XAxis dataKey="day" tick={{ fontSize: 11, fontFamily: font.body }} stroke={color.textFaint} />
                  <YAxis tick={{ fontSize: 11, fontFamily: font.body }} stroke={color.textFaint} allowDecimals={false} />
                  <Tooltip {...chartTooltipStyle} />
                  <Line type="monotone" dataKey="count" stroke={color.primary} strokeWidth={2} dot={{ r: 3, fill: color.primary }} />
                </LineChart>
              </ResponsiveContainer>
            </Card>
          </div>

          <Card style={{ marginBottom: space(5) }} padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0` }}>
              <CardHeader title="Lead Sources" subtitle="Total vs. converted" />
            </div>
            <DataTable columns={sourceColumns} rows={sourceRows} rowKey={r => r.source} emptyMessage="No source data yet." />
          </Card>

          <Card padded={false}>
            <div style={{ padding: `${space(5)} ${space(6)} 0`, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <CardHeader title="Recent Leads" />
              <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} style={{ ...inputStyle, width: 'auto', marginBottom: space(4) }}>
                <option value="">All statuses</option>
                {Object.keys(FUNNEL_LABELS).map(k => <option key={k} value={k}>{FUNNEL_LABELS[k]}</option>)}
              </select>
            </div>
            <DataTable columns={leadColumns} rows={leads} rowKey={r => r.id} emptyMessage="No leads found." />
          </Card>
        </>
      )}
    </Layout>
  );
}
