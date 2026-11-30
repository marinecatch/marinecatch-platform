import { color, radius } from '../tokens.js';

const TONES = {
  neutral: { bg: '#EEF1F6', fg: color.textMuted },
  success: { bg: color.successBg, fg: color.success },
  warning: { bg: color.warningBg, fg: color.warning },
  danger:  { bg: color.dangerBg,  fg: color.danger },
  info:    { bg: color.infoBg,    fg: color.primary },
  accent:  { bg: '#FCE4EA', fg: color.accentDark },
};

export function Badge({ children, tone = 'neutral' }) {
  const t = TONES[tone] || TONES.neutral;
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 4,
      background: t.bg, color: t.fg, fontWeight: 700, fontSize: 11.5,
      padding: '3px 10px', borderRadius: radius.pill, letterSpacing: '0.01em',
      whiteSpace: 'nowrap',
    }}>
      {children}
    </span>
  );
}

/** Maps common status strings to a sensible tone automatically. */
export function StatusBadge({ status }) {
  const s = (status || '').toLowerCase();
  const map = {
    paid: 'success', confirmed: 'success', delivered: 'success', verified: 'success', available: 'success', active: 'success', approved: 'success', fulfilled: 'success',
    pending: 'warning', processing: 'info', reserved: 'info', awaiting: 'warning', in_use: 'info',
    cancelled: 'danger', expired: 'danger', failed: 'danger', rejected: 'danger', unverified: 'danger', damaged: 'danger', lost: 'danger', delayed: 'danger',
  };
  return <Badge tone={map[s] || 'neutral'}>{status}</Badge>;
}
