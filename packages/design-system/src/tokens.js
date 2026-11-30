// @marinecatch/design-system — design tokens
// Single source of truth for color, type, spacing, radius & shadow across
// the admin, fisher and buyer apps. Values for primary/accent/ink are taken
// directly from frontend/landing/index.html so the marketing site and the
// authenticated apps share one brand system.

export const color = {
  // Brand
  primary: '#1D60AE',
  primaryLight: '#2070C0',
  primaryDark: '#15468A',
  accent: '#EE3969',      // crimson — the brand's third color, previously unused in-app
  accentDark: '#D02A55',
  accentBlue: '#00B3F0',
  ink: '#0D1A2E',         // the real dark-navy surface used on the landing page's nav/footer

  // Surfaces
  bg: '#F4F7FB',
  surface: '#FFFFFF',
  surfaceSunken: '#F7FAFC',
  border: '#E6EBF2',
  borderStrong: '#D7DEE8',

  // Text
  text: '#15202E',
  textMuted: '#5B6B82',
  textFaint: '#94A3B8',
  textOnInk: '#F2F6FC',
  textOnInkMuted: 'rgba(242,246,252,0.64)',

  // Semantic
  success: '#1C8A5E',
  successBg: '#E2F6EC',
  warning: '#B7791F',
  warningBg: '#FDF3DA',
  danger: '#C53047',
  dangerBg: '#FBE2E6',
  info: '#1D60AE',
  infoBg: '#E5EFFA',

  // Chart series (ordered, brand-first)
  chart: ['#1D60AE', '#EE3969', '#00B3F0', '#1C8A5E', '#B7791F', '#5B6B82'],
};

export const font = {
  display: "'Plus Jakarta Sans', 'Segoe UI', -apple-system, sans-serif",
  body: "'Inter', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif",
};

export const type = {
  h1: { fontFamily: font.display, fontSize: 28, fontWeight: 700, letterSpacing: '-0.01em', lineHeight: 1.2 },
  h2: { fontFamily: font.display, fontSize: 20, fontWeight: 700, letterSpacing: '-0.01em', lineHeight: 1.3 },
  h3: { fontFamily: font.display, fontSize: 16, fontWeight: 600, lineHeight: 1.4 },
  body: { fontFamily: font.body, fontSize: 14, fontWeight: 400, lineHeight: 1.6 },
  bodySm: { fontFamily: font.body, fontSize: 13, fontWeight: 400, lineHeight: 1.5 },
  label: { fontFamily: font.body, fontSize: 11.5, fontWeight: 700, letterSpacing: '0.06em', textTransform: 'uppercase' },
  mono: { fontFamily: "'JetBrains Mono', monospace", fontSize: 13 },
};

export const space = (n) => `${n * 4}px`; // 4px base unit — space(1)=4px, space(4)=16px, space(6)=24px...

export const radius = { sm: 6, md: 10, lg: 14, xl: 20, pill: 999 };

export const shadow = {
  xs: '0 1px 2px rgba(13,26,46,0.05)',
  sm: '0 1px 3px rgba(13,26,46,0.08), 0 1px 2px rgba(13,26,46,0.04)',
  md: '0 4px 12px rgba(13,26,46,0.08), 0 2px 4px rgba(13,26,46,0.04)',
  lg: '0 12px 28px rgba(13,26,46,0.12), 0 4px 8px rgba(13,26,46,0.04)',
  inkGlow: '0 8px 24px rgba(29,96,174,0.25)',
};

export const breakpoint = { sm: 640, md: 900, lg: 1200, xl: 1440 };
