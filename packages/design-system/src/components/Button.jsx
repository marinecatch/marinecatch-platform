import { useState } from 'react';
import { color, radius } from '../tokens.js';

const VARIANTS = {
  primary:   { bg: color.primary,   fg: '#fff', border: 'transparent', hoverBg: color.primaryDark },
  accent:    { bg: color.accent,    fg: '#fff', border: 'transparent', hoverBg: color.accentDark },
  secondary: { bg: '#fff',          fg: color.text, border: color.borderStrong, hoverBg: color.surfaceSunken },
  danger:    { bg: '#fff',          fg: color.danger, border: color.dangerBg, hoverBg: color.dangerBg },
  ghost:     { bg: 'transparent',   fg: color.primary, border: 'transparent', hoverBg: color.infoBg },
};
const SIZES = {
  sm: { padding: '6px 12px', fontSize: 12.5 },
  md: { padding: '9px 18px', fontSize: 13.5 },
  lg: { padding: '12px 24px', fontSize: 14.5 },
};

export function Button({ children, variant = 'primary', size = 'md', disabled, style, ...rest }) {
  const [hover, setHover] = useState(false);
  const v = VARIANTS[variant] || VARIANTS.primary;
  const s = SIZES[size] || SIZES.md;
  return (
    <button
      disabled={disabled}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 8,
        background: disabled ? '#E6EBF2' : (hover ? v.hoverBg : v.bg),
        color: disabled ? color.textFaint : v.fg,
        border: `1px solid ${hover && variant === 'secondary' ? color.borderStrong : v.border}`,
        borderRadius: radius.md, fontWeight: 600, cursor: disabled ? 'not-allowed' : 'pointer',
        transition: 'background 0.15s ease, transform 0.1s ease',
        transform: hover && !disabled ? 'translateY(-1px)' : 'none',
        ...s,
        ...style,
      }}
      {...rest}
    >
      {children}
    </button>
  );
}
