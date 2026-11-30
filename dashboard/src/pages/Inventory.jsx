// src/pages/Inventory.jsx
import { useEffect, useState } from 'react';
import { Search, RefreshCw, Tag, Layers, Scale, Wallet, AlertTriangle } from 'lucide-react';
import Layout from '../components/Layout';
import { getInventory, updateLot } from '../services/api';
import {
  Card, StatCard, StatusBadge, Button, DataTable,
  Modal, FormField, inputStyle, color, space,
} from '@marinecatch/design-system';

const SPECIES = ['tuna','octopus','prawns','lobster','snapper','kingfish','sardines','crab'];

export default function Inventory() {
  const [lots, setLots]         = useState([]);
  const [loading, setLoading]   = useState(true);
  const [species, setSpecies]   = useState('');
  const [modal, setModal]       = useState(null);
  const [price, setPrice]       = useState('');
  const [weight, setWeight]     = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const params = {};
      if (species) params.species = species;
      const res = await getInventory(params);
      setLots(res.data.lots || []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [species]);

  const openSetPrice = (lot) => {
    setModal(lot);
    setPrice(lot.selling_price_per_kg || '');
    setWeight(lot.weight_kg || lot.available_kg || '');
  };

  const savePrice = async () => {
    if (!modal) return;
    const payload = {};
    if (price)  payload.selling_price_per_kg = parseFloat(price);
    if (weight) payload.weight_kg = parseFloat(weight);
    try {
      await updateLot(modal.id, payload);
      setModal(null);
      load();
    } catch (e) { alert('Failed to update'); }
  };

  const totalKg  = lots.reduce((s, l) => s + (l.available_kg || 0), 0);
  const totalVal = lots.reduce((s, l) => s + ((l.available_kg || 0) * (l.selling_price_per_kg || 0)), 0);
  const unpriced = lots.filter(l => !l.selling_price_per_kg || l.selling_price_per_kg === 0).length;

  const columns = [
    { key: 'lot_number', label: 'Lot #', render: r => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.lot_number}</span> },
    { key: 'species', label: 'Species', render: r => <span style={{ fontWeight: 600, textTransform: 'capitalize' }}>{r.species}</span> },
    { key: 'weight_kg', label: 'Weight', render: r => `${r.weight_kg || r.available_kg || 0} kg` },
    { key: 'available_kg', label: 'Available', render: r => `${r.available_kg || 0} kg` },
    { key: 'selling_price_per_kg', label: 'Price/kg', render: r => (
      <span style={{ fontWeight: 700, color: r.selling_price_per_kg ? color.success : color.warning }}>
        {r.selling_price_per_kg ? `KES ${r.selling_price_per_kg.toLocaleString()}` : 'Unpriced'}
      </span>
    ) },
    { key: 'landing_site', label: 'Location', render: r => <span style={{ textTransform: 'capitalize' }}>{r.landing_site}</span> },
    { key: 'source_name', label: 'Fisher' },
    { key: 'lot_status', label: 'Status', render: r => <StatusBadge status={r.lot_status || 'available'} /> },
    { key: 'action', label: '', render: r => (
      <Button size="sm" variant="secondary" onClick={() => openSetPrice(r)}>
        <Tag size={12} /> Set Price
      </Button>
    ) },
  ];

  return (
    <Layout title="Inventory" subtitle="All seafood lots — available, reserved, sold">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: space(4), marginBottom: space(6) }}>
        <StatCard label="Total Lots" value={lots.length} icon={Layers} />
        <StatCard label="Available" value={`${totalKg.toLocaleString()} kg`} icon={Scale} tone="success" />
        <StatCard label="Inventory Value" value={`KES ${Math.round(totalVal).toLocaleString()}`} icon={Wallet} tone="accent" />
        <StatCard label="Unpriced" value={unpriced} icon={AlertTriangle} tone={unpriced > 0 ? 'danger' : 'default'} />
      </div>

      <Card style={{ marginBottom: space(4), display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        <Search size={16} color={color.textFaint} />
        <select value={species} onChange={e => setSpecies(e.target.value)} style={{ ...inputStyle, width: 'auto', padding: '7px 12px' }}>
          <option value="">All Species</option>
          {SPECIES.map(s => <option key={s} value={s}>{s.charAt(0).toUpperCase() + s.slice(1)}</option>)}
        </select>
        <Button variant="ghost" size="sm" onClick={load} style={{ marginLeft: 'auto' }}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </Card>

      <Card padded={false}>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: color.textMuted }}>Loading inventory...</div>
        ) : (
          <DataTable columns={columns} rows={lots} rowKey={r => r.id} emptyMessage="No lots match this filter." />
        )}
      </Card>

      <Modal
        open={!!modal}
        onClose={() => setModal(null)}
        title="Update Lot"
        subtitle={modal ? `${modal.lot_number} — ${modal.species}` : ''}
        footer={<>
          <Button variant="ghost" onClick={() => setModal(null)}>Cancel</Button>
          <Button onClick={savePrice}>Save</Button>
        </>}
      >
        <FormField label="Weight (kg)">
          <input type="number" value={weight} onChange={e => setWeight(e.target.value)} style={inputStyle} placeholder="e.g. 50" />
        </FormField>
        <FormField label="Price per kg (KES)">
          <input type="number" value={price} onChange={e => setPrice(e.target.value)} style={inputStyle} placeholder="e.g. 780" />
        </FormField>
      </Modal>
    </Layout>
  );
}
