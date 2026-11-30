import { color, radius, shadow, space } from '../tokens.js';

export function Card({ children, style, padded = true, elevated = false, ...rest }) {
  return (
    <div
      style={{
        background: color.surface,
        borderRadius: radius.lg,
        border: `1px solid ${color.border}`,
        boxShadow: elevated ? shadow.md : shadow.xs,
        padding: padded ? `${space(5)} ${space(6)}` : 0,
        ...style,
      }}
      {...rest}
    >
      {children}
    </div>
  );
}

export function CardHeader({ title, subtitle, action }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: space(4) }}>
      <div>
        <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 700, fontSize: 15, color: color.text }}>{title}</div>
        {subtitle && <div style={{ fontSize: 12.5, color: color.textMuted, marginTop: 2 }}>{subtitle}</div>}
      </div>
      {action}
    </div>
  );
}
