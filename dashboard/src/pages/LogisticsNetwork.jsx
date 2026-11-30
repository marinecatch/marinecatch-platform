// src/pages/LogisticsNetwork.jsx
import { useEffect, useState } from 'react';
import Layout from '../components/Layout';
import {
  getLogisticsNetworkSummary, getLogisticsPartners, getStorageNodes, getCoolers,
  getActiveJobs, getOpenExceptions, getPendingPartnerApplications, approvePartnerApplication, resolveException,
} from '../services/api';
import { Card, StatCard, Tabs, DataTable, Badge, Button, color } from '@marinecatch/design-system';
import { Handshake, Warehouse, Gauge, Package, PackageCheck, PackageX, Truck, AlertOctagon } from 'lucide-react';

const TABS = ['Overview', 'Partners', 'Storage Nodes', 'Coolers', 'Active Jobs', 'Exceptions', 'Partner Applications'];

const COOLER_TONE = { available: 'success', in_use: 'info', damaged: 'danger', lost: 'danger' };
const SEVERITY_TONE = { low: 'info', medium: 'warning', high: 'danger', critical: 'danger' };

export default function LogisticsNetwork() {
  const [tab, setTab] = useState(TABS[0]);
  const [summary, setSummary]       = useState(null);
  const [partners, setPartners]     = useState([]);
  const [nodes, setNodes]           = useState([]);
  const [coolers, setCoolers]       = useState([]);
  const [jobs, setJobs]             = useState([]);
  const [exceptions, setExceptions] = useState([]);
  const [applications, setApplications] = useState([]);
  const [loading, setLoading]       = useState(true);

  const load = () => {
    setLoading(true);
    Promise.all([
      getLogisticsNetworkSummary(), getLogisticsPartners(), getStorageNodes(), getCoolers(),
      getActiveJobs(), getOpenExceptions(), getPendingPartnerApplications(),
    ]).then(([s, p, n, c, j, e, a]) => {
      setSummary(s.data);
      setPartners(p.data.partners || []);
      setNodes(n.data.nodes || []);
      setCoolers(c.data.coolers || []);
      setJobs(j.data.jobs || []);
      setExceptions(e.data.exceptions || []);
      setApplications(a.data.applications || []);
    }).catch(console.error).finally(() => setLoading(false));
  };

  useEffect(load, []);

  const approve = async (id) => {
    try { await approvePartnerApplication(id); load(); } catch { alert('Could not approve partner.'); }
  };
  const resolve = async (id) => {
    const notes = window.prompt('Resolution notes:');
    if (notes === null) return;
    try { await resolveException(id, { resolution_notes: notes }); load(); } catch { alert('Could not resolve exception.'); }
  };

  const partnerCols = [
    { key: 'name', label: 'Name', render: r => <span style={{ fontWeight: 600 }}>{r.name}</span> },
    { key: 'partner_type', label: 'Type' },
    { key: 'contact_phone', label: 'Phone' },
    { key: 'coverage_areas', label: 'Coverage', render: r => r.coverage_areas || '—' },
    { key: 'cold_chain_capable', label: 'Cold Chain', render: r => r.cold_chain_capable ? 'Yes' : 'No' },
    { key: 'on_time_rate', label: 'On-Time Rate', render: r => r.on_time_rate != null ? `${r.on_time_rate}%` : '—' },
    { key: 'total_jobs_completed', label: 'Jobs Done' },
  ];

  const nodeCols = [
    { key: 'name', label: 'Name', render: r => <span style={{ fontWeight: 600 }}>{r.name}</span> },
    { key: 'operator_name', label: 'Operator', render: r => r.operator_name || '—' },
    { key: 'location', label: 'Location' },
    { key: 'capacity_kg', label: 'Capacity', render: r => `${r.capacity_kg}kg` },
    { key: 'available_kg', label: 'Available', render: r => `${r.available_kg}kg` },
    { key: 'power_source', label: 'Power', render: r => r.power_source || '—' },
    { key: 'has_ice_machine', label: 'Ice Machine', render: r => r.has_ice_machine ? 'Yes' : 'No' },
  ];

  const coolerCols = [
    { key: 'asset_code', label: 'Asset Code', render: r => <span style={{ fontWeight: 600 }}>{r.asset_code}</span> },
    { key: 'capacity_kg', label: 'Capacity', render: r => `${r.capacity_kg}kg` },
    { key: 'owner', label: 'Owner' },
    { key: 'status', label: 'Status', render: r => <Badge tone={COOLER_TONE[r.status] || 'neutral'}>{r.status}</Badge> },
    { key: 'current_holder', label: 'Holder', render: r => r.current_holder || '—' },
    { key: 'current_location', label: 'Location', render: r => r.current_location || '—' },
  ];

  const jobCols = [
    { key: 'job_type', label: 'Type', render: r => <span style={{ fontWeight: 600 }}>{r.job_type}</span> },
    { key: 'status', label: 'Status', render: r => <Badge tone={r.status === 'delayed' ? 'danger' : 'info'}>{r.status}</Badge> },
    { key: 'pickup_location', label: 'Pickup' },
    { key: 'destination_location', label: 'Destination' },
    { key: 'partner_name', label: 'Partner', render: r => r.partner_name || '—' },
    { key: 'tracking_reference', label: 'Tracking', render: r => <span style={{ fontSize: 12, color: color.textMuted }}>{r.tracking_reference || '—'}</span> },
    { key: 'cost_kes', label: 'Cost', render: r => r.cost_kes ? `KES ${r.cost_kes.toLocaleString()}` : '—' },
  ];

  const exceptionCols = [
    { key: 'exception_type', label: 'Type', render: r => <span style={{ fontWeight: 600 }}>{r.exception_type}</span> },
    { key: 'severity', label: 'Severity', render: r => <Badge tone={SEVERITY_TONE[r.severity] || 'neutral'}>{r.severity}</Badge> },
    { key: 'description', label: 'Description' },
    { key: 'resolution_status', label: 'Status' },
    { key: 'reported_by', label: 'Reported By', render: r => r.reported_by || '—' },
    { key: 'reported_at', label: 'Reported At', render: r => <span style={{ color: color.textMuted }}>{r.reported_at ? new Date(r.reported_at).toLocaleString() : '—'}</span> },
    { key: 'action', label: '', render: r => <Button size="sm" variant="ghost" onClick={() => resolve(r.id)}>Resolve</Button> },
  ];

  const applicationCols = [
    { key: 'name', label: 'Name', render: r => <span style={{ fontWeight: 600 }}>{r.name}</span> },
    { key: 'partner_type', label: 'Type' },
    { key: 'contact', label: 'Contact', render: r => `${r.contact_person} · ${r.contact_phone}` },
    { key: 'coverage_areas', label: 'Coverage', render: r => r.coverage_areas || '—' },
    { key: 'cold_chain_capable', label: 'Cold Chain', render: r => r.cold_chain_capable ? 'Yes' : 'No' },
    { key: 'onboarded_at', label: 'Applied', render: r => <span style={{ color: color.textMuted }}>{r.onboarded_at ? new Date(r.onboarded_at).toLocaleDateString() : '—'}</span> },
    { key: 'action', label: '', render: r => <Button size="sm" variant="primary" onClick={() => approve(r.id)}>Approve</Button> },
  ];

  return (
    <Layout title="Logistics Network" subtitle="Partners, storage nodes, coolers, transport jobs & exceptions">
      <Tabs options={TABS} value={tab} onChange={setTab} />

      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading logistics network...</div>
      ) : (
        <>
          {tab === 'Overview' && summary && (
            <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
              <StatCard label="Active Partners" value={summary.partners.total_active} icon={Handshake} />
              <StatCard label="Storage Nodes" value={summary.storage.total_nodes} icon={Warehouse} />
              <StatCard label="Storage Capacity" value={`${summary.storage.total_capacity_kg.toLocaleString()}kg`} icon={Warehouse} />
              <StatCard label="Storage Utilization" value={`${summary.storage.utilization_pct}%`} icon={Gauge} />
              <StatCard label="Coolers (total)" value={summary.coolers.total} icon={Package} />
              <StatCard label="Coolers Available" value={summary.coolers.available} icon={PackageCheck} tone="success" />
              <StatCard label="Coolers Lost/Damaged" value={summary.coolers.lost_or_damaged} icon={PackageX} tone="danger" />
              <StatCard label="Active Jobs" value={summary.jobs.active} icon={Truck} />
              <StatCard label="Delayed Jobs" value={summary.jobs.delayed} icon={Truck} tone="danger" />
              <StatCard label="Open Exceptions" value={summary.exceptions.open ?? exceptions.length} icon={AlertOctagon} tone="danger" />
            </div>
          )}

          {tab === 'Partners' && (
            <Card padded={false}>
              <DataTable columns={partnerCols} rows={partners} rowKey={r => r.id} emptyMessage="No partners." />
            </Card>
          )}

          {tab === 'Storage Nodes' && (
            <Card padded={false}>
              <DataTable columns={nodeCols} rows={nodes} rowKey={r => r.id} emptyMessage="No storage nodes." />
            </Card>
          )}

          {tab === 'Coolers' && (
            <Card padded={false}>
              <DataTable columns={coolerCols} rows={coolers} rowKey={r => r.id} emptyMessage="No coolers registered." />
            </Card>
          )}

          {tab === 'Active Jobs' && (
            <Card padded={false}>
              <DataTable columns={jobCols} rows={jobs} rowKey={r => r.id} emptyMessage="No active jobs." />
            </Card>
          )}

          {tab === 'Exceptions' && (
            <Card padded={false}>
              <DataTable columns={exceptionCols} rows={exceptions} rowKey={r => r.id} emptyMessage="No open exceptions." />
            </Card>
          )}

          {tab === 'Partner Applications' && (
            <Card padded={false}>
              <DataTable columns={applicationCols} rows={applications} rowKey={r => r.id} emptyMessage="No pending applications." />
            </Card>
          )}
        </>
      )}
    </Layout>
  );
}
