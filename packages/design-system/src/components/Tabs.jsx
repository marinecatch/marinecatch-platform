import { color } from '../tokens.js';

export function Tabs({ options, value, onChange }) {
  return (
    <div style={{ display: 'flex', gap: 4, borderBottom: `1px solid ${color.border}`, marginBottom: 20, overflowX: 'auto' }}>
      {options.map(opt => {
        const active = value === opt;
        return (
          <button key={opt} onClick={() => onChange(opt)} style={{
            padding: '10px 16px', border: 'none', background: 'transparent', cursor: 'pointer',
            fontWeight: active ? 700 : 500, color: active ? color.primary : color.textMuted,
            borderBottom: active ? `2.5px solid ${color.primary}` : '2.5px solid transparent',
            fontSize: 13.5, whiteSpace: 'nowrap', marginBottom: -1, transition: 'color 0.15s ease',
          }}>
            {opt}
          </button>
        );
      })}
    </div>
  );
}
