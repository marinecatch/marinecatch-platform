import { X } from 'lucide-react';
import { color, font, radius, shadow, space } from '../tokens.js';

export function Modal({ open, onClose, title, subtitle, width = 440, children, footer }) {
  if (!open) return null;
  return (
    <div
      onClick={onClose}
      style={{
        position: 'fixed', inset: 0, background: 'rgba(13,26,46,0.55)', display: 'flex',
        alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: space(4),
      }}
    >
      <div
        onClick={e => e.stopPropagation()}
        style={{
          background: '#fff', borderRadius: radius.lg, padding: space(7), width,
          maxWidth: '100%', maxHeight: '88vh', overflowY: 'auto', boxShadow: shadow.lg,
          fontFamily: font.body,
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: subtitle ? 4 : space(5) }}>
          <div style={{ fontFamily: font.display, fontSize: 18, fontWeight: 800, color: color.ink }}>{title}</div>
          <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: color.textFaint, padding: 2, marginTop: -2 }}>
            <X size={18} />
          </button>
        </div>
        {subtitle && <div style={{ fontSize: 13, color: color.textMuted, marginBottom: space(5) }}>{subtitle}</div>}

        {children}

        {footer && (
          <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: space(6) }}>
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

export function FormField({ label, children }) {
  return (
    <div style={{ marginBottom: space(4) }}>
      <label style={{ display: 'block', fontSize: 11.5, fontWeight: 700, color: color.textMuted, textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 6 }}>
        {label}
      </label>
      {children}
    </div>
  );
}

export const inputStyle = {
  width: '100%', padding: '9px 12px', border: `1px solid ${color.border}`,
  borderRadius: radius.md, fontSize: 14, boxSizing: 'border-box', fontFamily: font.body,
  color: color.text, outline: 'none',
};
