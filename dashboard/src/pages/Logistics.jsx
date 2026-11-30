// src/pages/Logistics.jsx
import { useEffect, useState } from 'react';
import { RefreshCw, MapPinned, Warehouse, Truck } from 'lucide-react';
import Layout from '../components/Layout';
import api from '../services/api';
import { Card, StatCard, Badge, Button, Tabs, DataTable, color, space } from '@marinecatch/design-system';

const STATUS_TONE = { active: 'success', coming_soon: 'warning', not_served: 'danger', in_transit: 'info' };

export default function Logistics() {
  const [zones, setZones]         = useState([]);
  const [hubs, setHubs]           = useState([]);
  const [shipments, setShipments] = useState([]);
  const [loading, setLoading]     = useState(true);
  const [tab, setTab]             = useState('Delivery Zones');

  const load = async () => {
    setLoading(true);
    try {
      const [z, h, s] = await Promise.allSettled([
        api.get('/api/v1/logistics/zones'),
        api.get('/api/v1/logistics/hubs'),
        api.get('/api/v1/logistics/shipments'),
      ]);
      if (z.status === 'fulfilled') setZones(z.value.data?.zones || z.value.data || []);
      if (h.status === 'fulfilled') setHubs(h.value.data?.hubs || h.value.data || []);
      if (s.status === 'fulfilled') setShipments(s.value.data?.shipments || s.value.data || []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const zoneColumns = [
    { key: 'zone_name', label: 'Zone', render: r => <span style={{ fontWeight: 600, color: color.ink }}>{r.zone_name}</span> },
    { key: 'counties', label: 'Coverage' },
    { key: 'min_order_kg', label: 'Min Order', render: r => `${r.min_order_kg} kg` },
    { key: 'estimated_delivery_days', label: 'Delivery Days', render: r => `${r.estimated_delivery_days} day(s)` },
    { key: 'same_day_available', label: 'Same Day', render: r => r.same_day_available ? '✓' : '—' },
    { key: 'status', label: 'Status', render: r => <Badge tone={STATUS_TONE[r.status] || 'neutral'}>{r.status?.replace('_', ' ')}</Badge> },
  ];

  const hubColumns = [
    { key: 'hub_name', label: 'Hub', render: r => <span style={{ fontWeight: 600, color: color.ink }}>{r.hub_name}</span> },
    { key: 'hub_code', label: 'Code', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.hub_code}</span> },
    { key: 'hub_type', label: 'Type', render: r => <span style={{ textTransform: 'capitalize' }}>{r.hub_type?.replace('_', ' ')}</span> },
    { key: 'location', label: 'Location', render: r => `${r.town}, ${r.county}` },
    { key: 'has_cold_storage', label: 'Cold Storage', render: r => r.has_cold_storage ? '✓' : '—' },
    { key: 'cold_storage_capacity_kg', label: 'Capacity', render: r => r.cold_storage_capacity_kg ? `${r.cold_storage_capacity_kg.toLocaleString()} kg` : '—' },
    { key: 'serves_zones', label: 'Zones' },
  ];

  const shipmentColumns = [
    { key: 'shipment_reference', label: 'Reference', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.shipment_reference}</span> },
    { key: 'order_id', label: 'Order' },
    { key: 'driver_name', label: 'Driver', render: r => r.driver_name || '—' },
    { key: 'vehicle_reg', label: 'Vehicle', render: r => r.vehicle_reg || '—' },
    { key: 'status', label: 'Status', render: r => <Badge tone={STATUS_TONE[r.status] || 'info'}>{r.status}</Badge> },
    { key: 'estimated_delivery_at', label: 'Estimated Delivery', render: r => r.estimated_delivery_at ? new Date(r.estimated_delivery_at).toLocaleDateString('en-KE') : '—' },
  ];

  return (
    <Layout title="Logistics" subtitle="Delivery zones, fulfillment hubs and shipments">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
        <StatCard label="Delivery Zones" value={zones.length} icon={MapPinned} />
        <StatCard label="Fulfillment Hubs" value={hubs.length} icon={Warehouse} tone="success" />
        <StatCard label="Active Shipments" value={shipments.filter(s => s.status === 'in_transit').length} icon={Truck} tone="accent" />
        <Button variant="ghost" size="sm" onClick={load} style={{ alignSelf: 'center' }}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </div>

      <Tabs options={['Delivery Zones', 'Fulfillment Hubs', 'Shipments']} value={tab} onChange={setTab} />

      <Card padded={false}>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: color.textMuted }}>Loading logistics...</div>
        ) : tab === 'Delivery Zones' ? (
          <DataTable columns={zoneColumns} rows={zones} rowKey={r => r.id} emptyMessage="No delivery zones configured." />
        ) : tab === 'Fulfillment Hubs' ? (
          <DataTable columns={hubColumns} rows={hubs} rowKey={r => r.id} emptyMessage="No fulfillment hubs configured." />
        ) : (
          <DataTable columns={shipmentColumns} rows={shipments} rowKey={r => r.id} emptyMessage="No shipments yet." />
        )}
      </Card>
    </Layout>
  );
}
