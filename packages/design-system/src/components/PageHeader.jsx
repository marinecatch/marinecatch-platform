import { color, font } from '../tokens.js';

export function PageHeader({ title, subtitle, action }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: 24, flexWrap: 'wrap', gap: 12 }}>
      <div>
        <h1 style={{ fontFamily: font.display, fontSize: 24, fontWeight: 800, color: color.ink, margin: 0, letterSpacing: '-0.015em' }}>
          {title}
        </h1>
        {subtitle && <div style={{ fontSize: 13.5, color: color.textMuted, marginTop: 4 }}>{subtitle}</div>}
      </div>
      {action}
    </div>
  );
}
