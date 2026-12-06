// src/pages/LPORequest.jsx
import { useState } from 'react';
import { X } from 'lucide-react';
import Layout from '../components/Layout';
import { submitLpoRequest } from '../services/api';
import { Card, Button, FormField, inputStyle, color, font, space, radius } from '@marinecatch/design-system';

const emptyItem = () => ({ species: '', quantity_kg: '', notes: '' });

export default function LPORequest() {
  const [lpoReference, setLpoReference] = useState('');
  const [items, setItems]               = useState([emptyItem()]);
  const [officer, setOfficer]           = useState('');
  const [expectedDate, setExpectedDate] = useState('');
  const [terms, setTerms]               = useState(7);
  const [address, setAddress]           = useState('');
  const [notes, setNotes]               = useState('');
  const [submitting, setSubmitting]     = useState(false);
  const [error, setError]               = useState('');
  const [success, setSuccess]           = useState(null);

  const setItem = (i, field, value) => {
    const next = [...items];
    next[i] = { ...next[i], [field]: value };
    setItems(next);
  };
  const addItem = () => setItems([...items, emptyItem()]);
  const removeItem = (i) => setItems(items.filter((_, idx) => idx !== i));

  const submit = async (e) => {
    e.preventDefault();
    setError(''); setSuccess(null);
    const validItems = items.filter(it => it.species && it.quantity_kg);
    if (!lpoReference || validItems.length === 0 || !address) {
      setError('LPO reference, at least one item (species + quantity) and a delivery address are required.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await submitLpoRequest({
        lpo_reference: lpoReference,
        items: validItems.map(it => ({ species: it.species, quantity_kg: parseFloat(it.quantity_kg), notes: it.notes || undefined })),
        procurement_officer: officer || undefined,
        expected_fulfillment_date: expectedDate || undefined,
        payment_terms_days: parseInt(terms, 10) || 7,
        delivery_address: address,
        notes: notes || undefined,
      });
      setSuccess(res.data);
      setLpoReference(''); setItems([emptyItem()]); setOfficer(''); setExpectedDate(''); setNotes('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not submit this LPO request.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout title="LPO Request" subtitle="Institutional buyers: submit a purchase order by species & quantity — our team assigns real lots and confirms">
      {success && (
        <div style={{
          background: color.successBg, borderRadius: radius.lg, padding: space(4),
          border: `1px solid ${color.success}33`, marginBottom: space(5), color: color.success,
        }}>
          ✓ {success.message} — status: <b>{success.status}</b>. You'll see the resulting order(s) in "My Orders" once fulfilled.
        </div>
      )}
      <Card>
        <form onSubmit={submit}>
          {error && <div style={{ background: color.dangerBg, color: color.danger, padding: '10px 14px', borderRadius: radius.md, fontSize: 13, marginBottom: space(4) }}>{error}</div>}

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: space(4), marginBottom: space(1) }}>
            <FormField label="LPO Reference *">
              <input value={lpoReference} onChange={e => setLpoReference(e.target.value)} placeholder="e.g. LPO-2026-0042" style={inputStyle} required />
            </FormField>
            <FormField label="Procurement officer">
              <input value={officer} onChange={e => setOfficer(e.target.value)} style={inputStyle} />
            </FormField>
            <FormField label="Expected fulfillment date">
              <input type="date" value={expectedDate} onChange={e => setExpectedDate(e.target.value)} style={inputStyle} />
            </FormField>
            <FormField label="Payment terms (days)">
              <input type="number" min="0" value={terms} onChange={e => setTerms(e.target.value)} style={inputStyle} />
            </FormField>
          </div>

          <FormField label="Delivery address *">
            <textarea value={address} onChange={e => setAddress(e.target.value)} rows={2} style={{ ...inputStyle, resize: 'vertical' }} required />
          </FormField>

          <div style={{ fontFamily: font.display, fontWeight: 700, fontSize: 15, color: color.ink, marginBottom: space(3) }}>Line Items</div>
          {items.map((it, i) => (
            <div key={i} style={{ display: 'flex', gap: 10, marginBottom: space(3), alignItems: 'center' }}>
              <input placeholder="Species" value={it.species} onChange={e => setItem(i, 'species', e.target.value)} style={{ ...inputStyle, flex: 2 }} />
              <input type="number" min="0" step="0.1" placeholder="Quantity (kg)" value={it.quantity_kg} onChange={e => setItem(i, 'quantity_kg', e.target.value)} style={{ ...inputStyle, flex: 1 }} />
              <input placeholder="Notes" value={it.notes} onChange={e => setItem(i, 'notes', e.target.value)} style={{ ...inputStyle, flex: 2 }} />
              {items.length > 1 && (
                <button type="button" onClick={() => removeItem(i)} style={{ border: 'none', background: 'transparent', color: color.danger, cursor: 'pointer', display: 'flex' }}>
                  <X size={16} />
                </button>
              )}
            </div>
          ))}
          <Button type="button" variant="secondary" size="sm" onClick={addItem} style={{ marginBottom: space(5) }}>
            + Add another species
          </Button>

          <FormField label="Notes">
            <textarea value={notes} onChange={e => setNotes(e.target.value)} rows={2} style={{ ...inputStyle, resize: 'vertical' }} />
          </FormField>

          <Button type="submit" disabled={submitting} size="lg">
            {submitting ? 'Submitting...' : 'Submit LPO Request'}
          </Button>
        </form>
      </Card>
    </Layout>
  );
}
