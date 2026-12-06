// src/pages/Marketplace.jsx
import { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import Layout from '../components/Layout';
import { useCart } from '../context/CartContext';
import { browseInventory } from '../services/api';
import { Card, Badge, Button, inputStyle, color, font, space, radius } from '@marinecatch/design-system';

export default function Marketplace() {
  const { addItem, items } = useCart();
  const [lots, setLots]       = useState([]);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState({ species: '', landing_site: '', condition: '', max_price_per_kg: '' });
  const [qty, setQty]         = useState({});
  const [added, setAdded]     = useState(null);

  const load = () => {
    setLoading(true);
    const params = {};
    Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v; });
    browseInventory(params).then(r => setLots(r.data.lots || [])).catch(console.error).finally(() => setLoading(false));
  };

  useEffect(load, []);

  const inCart = (lotId) => items.some(i => i.lot_id === lotId);

  const addToCart = (lot) => {
    const q = parseFloat(qty[lot.id]) || lot.available_kg;
    if (q <= 0 || q > lot.available_kg) {
      alert(`Enter a quantity between 0 and ${lot.available_kg}kg.`);
      return;
    }
    addItem(lot, q);
    setAdded(lot.id);
    setTimeout(() => setAdded(null), 1500);
  };

  return (
    <Layout title="Marketplace" subtitle="Fresh catch available right now, direct from fishers and suppliers">
      <Card style={{ marginBottom: space(5), display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
        <input placeholder="Species" value={filters.species} onChange={e => setFilters({ ...filters, species: e.target.value })} style={{ ...inputStyle, width: 'auto' }} />
        <input placeholder="Landing site" value={filters.landing_site} onChange={e => setFilters({ ...filters, landing_site: e.target.value })} style={{ ...inputStyle, width: 'auto' }} />
        <select value={filters.condition} onChange={e => setFilters({ ...filters, condition: e.target.value })} style={{ ...inputStyle, width: 'auto' }}>
          <option value="">Any condition</option>
          <option value="fresh">Fresh</option>
          <option value="iced">Iced</option>
          <option value="frozen">Frozen</option>
        </select>
        <input type="number" placeholder="Max price/kg" value={filters.max_price_per_kg} onChange={e => setFilters({ ...filters, max_price_per_kg: e.target.value })} style={{ ...inputStyle, width: 130 }} />
        <Button onClick={load}><Search size={14} /> Search</Button>
      </Card>

      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: color.textMuted }}>Loading marketplace...</div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: space(4) }}>
          {lots.map(lot => (
            <Card key={lot.id} elevated style={{ display: 'flex', flexDirection: 'column' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: space(2) }}>
                <div style={{ fontFamily: font.display, fontWeight: 700, fontSize: 15.5, color: color.ink, textTransform: 'capitalize' }}>{lot.species}</div>
                <Badge tone={lot.grade === 'A' ? 'success' : 'warning'}>Grade {lot.grade || '—'}</Badge>
              </div>
              <div style={{ fontSize: 12, color: color.textMuted, marginBottom: space(3), textTransform: 'capitalize' }}>
                {lot.landing_site} · {lot.condition} · {lot.product_form?.replace(/_/g, ' ')}
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4, fontSize: 13 }}>
                <span style={{ color: color.textMuted }}>Available</span>
                <span style={{ fontWeight: 600 }}>{lot.available_kg}kg</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: space(4), fontSize: 13 }}>
                <span style={{ color: color.textMuted }}>Price/kg</span>
                <span style={{ fontWeight: 700, color: color.success }}>KES {lot.selling_price_per_kg}</span>
              </div>
              <div style={{ display: 'flex', gap: 8, marginTop: 'auto' }}>
                <input
                  type="number" placeholder={`up to ${lot.available_kg}`} min="0.1" max={lot.available_kg} step="0.1"
                  value={qty[lot.id] ?? ''} onChange={e => setQty({ ...qty, [lot.id]: e.target.value })}
                  style={{ ...inputStyle, flex: 1, padding: '8px 12px' }}
                />
                <Button
                  onClick={() => addToCart(lot)}
                  variant={added === lot.id ? 'primary' : inCart(lot.id) ? 'accent' : 'primary'}
                  style={added === lot.id ? { background: color.success, borderColor: color.success } : undefined}
                  size="sm"
                >
                  {added === lot.id ? 'Added ✓' : inCart(lot.id) ? 'Update' : 'Add to Cart'}
                </Button>
              </div>
              {lot.estimated_expiry && (
                <div style={{ fontSize: 11, color: color.danger, marginTop: space(2) }}>
                  Best before {new Date(lot.estimated_expiry).toLocaleDateString()}
                </div>
              )}
            </Card>
          ))}
          {lots.length === 0 && (
            <div style={{
              gridColumn: '1 / -1', background: color.surface, borderRadius: radius.lg, padding: 40,
              textAlign: 'center', color: color.textFaint, border: `1px solid ${color.border}`,
            }}>
              No lots match your filters right now.
            </div>
          )}
        </div>
      )}
    </Layout>
  );
}
