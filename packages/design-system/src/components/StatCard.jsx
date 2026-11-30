import { color, radius, shadow, space, font } from '../tokens.js';

const TONES = {
  default: { fg: color.ink, iconBg: color.infoBg, iconFg: color.primary },
  success: { fg: color.success, iconBg: color.successBg, iconFg: color.success },
  danger:  { fg: color.danger,  iconBg: color.dangerBg,  iconFg: color.danger },
  accent:  { fg: color.accentDark, iconBg: '#FCE4EA', iconFg: color.accent },
};

export function StatCard({ label, value, sub, icon: Icon, tone = 'default', trend }) {
  const t = TONES[tone] || TONES.default;
  return (
    <div style={{
      background: color.surface, borderRadius: radius.lg, border: `1px solid ${color.border}`,
      boxShadow: shadow.xs, padding: `${space(4)} ${space(5)}`, flex: '1 1 190px', minWidth: 190,
      display: 'flex', flexDirection: 'column', gap: space(2),
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ ...labelStyle }}>{label}</span>
        {Icon && (
          <div style={{ width: 30, height: 30, borderRadius: radius.md, background: t.iconBg, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <Icon size={16} color={t.iconFg} />
          </div>
        )}
      </div>
      <div style={{ fontFamily: font.display, fontWeight: 800, fontSize: 26, color: t.fg, letterSpacing: '-0.01em' }}>{value}</div>
      {(sub || trend) && (
        <div style={{ fontSize: 12, color: color.textMuted, display: 'flex', alignItems: 'center', gap: 6 }}>
          {trend && (
            <span style={{ color: trend > 0 ? color.success : trend < 0 ? color.danger : color.textMuted, fontWeight: 700 }}>
              {trend > 0 ? '▲' : trend < 0 ? '▼' : '—'} {Math.abs(trend)}%
            </span>
          )}
          {sub}
        </div>
      )}
    </div>
  );
}

const labelStyle = {
  fontSize: 11, fontWeight: 700, letterSpacing: '0.06em', textTransform: 'uppercase', color: color.textFaint,
};
