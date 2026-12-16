// src/pages/LogCatch.jsx
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Layout from '../components/Layout';
import { createLot } from '../services/api';
import { Card, CardHeader, FormField, inputStyle, Button, color, space } from '@marinecatch/design-system';

const SPECIES = ['Octopus', 'Red Snapper', 'Kingfish', 'Tuna', 'Lobster', 'Prawns', 'Rabbitfish', 'Parrotfish', 'Grouper', 'Other'];
const CONDITIONS = ['fresh', 'iced', 'frozen'];
const FORMS = ['whole_ungutted', 'whole_gutted', 'fillet', 'live'];

const today = () => new Date().toISOString().slice(0, 10);

export default function LogCatch() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    species: '', weight_kg: '', selling_price_per_kg: '', landing_site: '',
    catch_date: today(), condition: 'fresh', product_form: 'whole_ungutted',
    landing_date: '', vessel_name: '', vessel_reg: '', bmu_reference: '',
    gear_type: '', min_price_per_kg: '', notes: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError]   = useState('');
  const [success, setSuccess] = useState(null);

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError(''); setSuccess(null);
    if (!form.species || !form.weight_kg || !form.selling_price_per_kg || !form.landing_site || !form.catch_date) {
      setError('Species, weight, price, landing site and catch date are required.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await createLot({
        species: form.species,
        weight_kg: parseFloat(form.weight_kg),
        selling_price_per_kg: parseFloat(form.selling_price_per_kg),
        landing_site: form.landing_site,
        catch_date: form.catch_date,
        condition: form.condition,
        product_form: form.product_form,
        landing_date: form.landing_date || undefined,
        vessel_name: form.vessel_name || undefined,
        vessel_reg: form.vessel_reg || undefined,
        bmu_reference: form.bmu_reference || undefined,
        gear_type: form.gear_type || undefined,
        min_price_per_kg: form.min_price_per_kg ? parseFloat(form.min_price_per_kg) : undefined,
        notes: form.notes || undefined,
      });
      setSuccess(res.data);
      setForm({
        species: '', weight_kg: '', selling_price_per_kg: '', landing_site: form.landing_site,
        catch_date: today(), condition: 'fresh', product_form: 'whole_ungutted',
        landing_date: '', vessel_name: form.vessel_name, vessel_reg: form.vessel_reg, bmu_reference: '',
        gear_type: form.gear_type, min_price_per_kg: '', notes: '',
      });
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not log this catch. Please check the details and try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout title="Log Catch" subtitle="List a new lot for buyers to see — it goes to inspection before it appears on the marketplace">
      <div style={{ display: 'flex', gap: space(5), flexWrap: 'wrap' }}>
        <Card style={{ flex: '2 1 420px' }}>
          <form onSubmit={submit}>
            {error && <div style={{ background: color.dangerBg, color: color.danger, padding: '10px 14px', borderRadius: 8, fontSize: 13, marginBottom: space(4) }}>{error}</div>}

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: space(4), marginBottom: space(4) }}>
              <FormField label="Species *">
                <select value={form.species} onChange={set('species')} style={inputStyle} required>
                  <option value="">Select species</option>
                  {SPECIES.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </FormField>
              <FormField label="Landing site *">
                <input value={form.landing_site} onChange={set('landing_site')} placeholder="e.g. Kibuyuni" style={inputStyle} required />
              </FormField>
              <FormField label="Weight (kg) *">
                <input type="number" step="0.1" min="0" value={form.weight_kg} onChange={set('weight_kg')} style={inputStyle} required />
              </FormField>
              <FormField label="Price per kg (KES) *">
                <input type="number" step="1" min="0" value={form.selling_price_per_kg} onChange={set('selling_price_per_kg')} style={inputStyle} required />
              </FormField>
              <FormField label="Catch date *">
                <input type="date" value={form.catch_date} onChange={set('catch_date')} max={today()} style={inputStyle} required />
              </FormField>
              <FormField label="Landing date">
                <input type="date" value={form.landing_date} onChange={set('landing_date')} max={today()} style={inputStyle} placeholder="Same as catch date if blank" />
              </FormField>
              <FormField label="Condition">
                <select value={form.condition} onChange={set('condition')} style={inputStyle}>
                  {CONDITIONS.map(c => <option key={c} value={c}>{c}</option>)}
                </select>
              </FormField>
              <FormField label="Product form">
                <select value={form.product_form} onChange={set('product_form')} style={inputStyle}>
                  {FORMS.map(f => <option key={f} value={f}>{f.replace(/_/g, ' ')}</option>)}
                </select>
              </FormField>
              <FormField label="Vessel name">
                <input value={form.vessel_name} onChange={set('vessel_name')} placeholder="e.g. Baraka II" style={inputStyle} />
              </FormField>
              <FormField label="Vessel registration">
                <input value={form.vessel_reg} onChange={set('vessel_reg')} style={inputStyle} />
              </FormField>
              <FormField label="Gear type">
                <input value={form.gear_type} onChange={set('gear_type')} placeholder="e.g. handline, gillnet" style={inputStyle} />
              </FormField>
              <FormField label="BMU reference">
                <input value={form.bmu_reference} onChange={set('bmu_reference')} placeholder="Beach Management Unit record no." style={inputStyle} />
              </FormField>
              <FormField label="Minimum price per kg (KES)">
                <input type="number" step="1" min="0" value={form.min_price_per_kg} onChange={set('min_price_per_kg')} placeholder="Floor price — won't sell below this" style={inputStyle} />
              </FormField>
            </div>

            <FormField label="Notes">
              <textarea value={form.notes} onChange={set('notes')} rows={3} style={{ ...inputStyle, resize: 'vertical' }} />
            </FormField>

            <Button type="submit" disabled={submitting} style={{ marginTop: space(2) }}>
              {submitting ? 'Submitting...' : 'Log Catch'}
            </Button>
          </form>
        </Card>

        <div style={{ flex: '1 1 260px' }}>
          {success ? (
            <Card style={{ background: color.successBg, border: `1px solid ${color.success}` }}>
              <div style={{ fontWeight: 700, color: color.success, marginBottom: space(2) }}>✓ {success.message}</div>
              <div style={{ fontSize: 13, color: color.success, lineHeight: 1.8 }}>
                <div>Lot #: <b>{success.lot_number}</b></div>
                <div>Traceability code: <b>{success.traceability_code}</b></div>
                <div>Total value: <b>KES {success.total_value_kes.toLocaleString()}</b></div>
              </div>
              <Button variant="secondary" size="sm" onClick={() => navigate('/')} style={{ marginTop: space(3) }}>
                View in My Catch
              </Button>
            </Card>
          ) : (
            <Card>
              <CardHeader title="What happens next?" />
              <div style={{ fontSize: 13, color: color.textMuted, lineHeight: 1.7 }}>
                New lots go through quality inspection before they're visible to buyers. You'll see the result on the Compliance & Reputation tab.
              </div>
            </Card>
          )}
        </div>
      </div>
    </Layout>
  );
}
