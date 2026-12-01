// src/pages/Cart.jsx
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Layout from '../components/Layout';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { checkoutCart } from '../services/api';
import { Card, CardHeader, Button, FormField, inputStyle, color, font, space, radius } from '@marinecatch/design-system';

export default function Cart() {
  const { user } = useAuth();
  const { items, updateQuantity, removeItem, clearCart, total } = useCart();
  const navigate = useNavigate();

  const [deliveryAddress, setDeliveryAddress] = useState('');
  const [phoneNumber, setPhoneNumber]         = useState(user?.phone || '');
  const [notes, setNotes]                     = useState('');
  const [submitting, setSubmitting]           = useState(false);
  const [error, setError]                     = useState('');
  const [success, setSuccess]                 = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    if (items.length === 0) { setError('Your cart is empty.'); return; }
    if (!deliveryAddress || !phoneNumber) { setError('Delivery address and phone number are required.'); return; }
    setSubmitting(true);
    try {
      const res = await checkoutCart({
        items: items.map(i => ({ lot_id: i.lot_id, quantity_kg: i.quantity_kg })),
        delivery_address: deliveryAddress,
        phone_number: phoneNumber,
        notes: notes || undefined,
      });
      setSuccess(res.data);
      clearCart();
    } catch (err) {
      setError(err.response?.data?.detail || 'Checkout failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  if (success) {
    return (
      <Layout title="Order Placed" subtitle="Complete payment on your phone to confirm">
        <Card style={{ padding: space(8), borderColor: color.successBg, textAlign: 'center' }}>
          <div style={{ fontSize: 40, marginBottom: space(3) }}>📲</div>
          <div style={{ fontFamily: font.display, fontSize: 17, fontWeight: 700, color: color.success, marginBottom: space(2) }}>{success.message}</div>
          <div style={{ fontSize: 13, color: color.textMuted, marginBottom: space(5) }}>
            Combined total: <b>KES {success.combined_total_kes.toLocaleString()}</b> across {success.order_ids.length} order(s)
          </div>
          <Button onClick={() => navigate('/orders')}>View My Orders</Button>
        </Card>
      </Layout>
    );
  }

  return (
    <Layout title="Cart" subtitle="Review your order and pay via M-Pesa">
      <div style={{ display: 'flex', gap: space(5), flexWrap: 'wrap' }}>
        <div style={{ flex: '2 1 420px' }}>
          {items.length === 0 ? (
            <div style={{
              background: color.surface, borderRadius: radius.lg, padding: 40, textAlign: 'center',
              color: color.textFaint, border: `1px solid ${color.border}`,
            }}>
              Your cart is empty — browse the Marketplace to add lots.
            </div>
          ) : (
            <Card>
              {items.map(i => (
                <div key={i.lot_id} style={{
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                  padding: `${space(3)} 0`, borderBottom: `1px solid ${color.border}`,
                }}>
                  <div>
                    <div style={{ fontWeight: 600, color: color.ink, textTransform: 'capitalize' }}>{i.species}</div>
                    <div style={{ fontSize: 12, color: color.textMuted }}>{i.lot_number} · {i.landing_site} · KES {i.price_per_kg}/kg</div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <input
                      type="number" min="0.1" max={i.available_kg} step="0.1" value={i.quantity_kg}
                      onChange={e => updateQuantity(i.lot_id, parseFloat(e.target.value) || 0)}
                      style={{ ...inputStyle, width: 80, padding: '6px 8px' }}
                    />
                    <span style={{ fontWeight: 700, width: 100, textAlign: 'right' }}>KES {(i.price_per_kg * i.quantity_kg).toLocaleString()}</span>
                    <Button variant="ghost" size="sm" onClick={() => removeItem(i.lot_id)} style={{ color: color.danger }}>Remove</Button>
                  </div>
                </div>
              ))}
              <div style={{ display: 'flex', justifyContent: 'space-between', paddingTop: space(4), fontFamily: font.display, fontSize: 18, fontWeight: 800 }}>
                <span>Total</span>
                <span style={{ color: color.success }}>KES {total.toLocaleString()}</span>
              </div>
            </Card>
          )}
        </div>

        <div style={{ flex: '1 1 320px' }}>
          <Card>
            <form onSubmit={submit}>
              <CardHeader title="Checkout" />
              {error && <div style={{ background: color.dangerBg, color: color.danger, padding: '10px 14px', borderRadius: radius.md, fontSize: 13, marginBottom: space(3) }}>{error}</div>}
              <FormField label="Delivery address *">
                <textarea value={deliveryAddress} onChange={e => setDeliveryAddress(e.target.value)} rows={2} style={{ ...inputStyle, resize: 'vertical' }} required />
              </FormField>
              <FormField label="M-Pesa phone number *">
                <input value={phoneNumber} onChange={e => setPhoneNumber(e.target.value)} placeholder="2547XXXXXXXX" style={inputStyle} required />
              </FormField>
              <FormField label="Notes">
                <textarea value={notes} onChange={e => setNotes(e.target.value)} rows={2} style={{ ...inputStyle, resize: 'vertical' }} />
              </FormField>
              <Button type="submit" disabled={submitting || items.length === 0} style={{ width: '100%', padding: '12px' }}>
                {submitting ? 'Sending STK Push...' : `Pay KES ${total.toLocaleString()} via M-Pesa`}
              </Button>
            </form>
          </Card>
        </div>
      </div>
    </Layout>
  );
}
