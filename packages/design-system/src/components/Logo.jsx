import iconUrl from '../../assets/icon.svg';
import fullUrl from '../../assets/logo-full.svg';
import { font } from '../tokens.js';

/**
 * Compact lockup for navbars/sidebars: real icon mark + wordmark set in the
 * brand typeface (the baked-in SVG wordmark is a tall vertical stack, not
 * usable inline — so here the text is live/HTML, not image).
 */
export function LogoMark({ height = 32, onDark = false, showWordmark = true }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
      <img src={iconUrl} alt="" style={{ height, width: 'auto', display: 'block' }} />
      {showWordmark && (
        <span style={{
          fontFamily: font.display, fontWeight: 700, fontSize: height * 0.5,
          color: onDark ? '#F2F6FC' : '#0D1A2E', letterSpacing: '-0.01em', lineHeight: 1,
          whiteSpace: 'nowrap',
        }}>
          MarineCatch <span style={{ color: '#EE3969' }}>Africa</span>
        </span>
      )}
    </div>
  );
}

/** Full vertical brand lockup (icon + MARINE catch AFRICA) for login/splash screens — light backgrounds only. */
export function LogoFull({ height = 160 }) {
  return <img src={fullUrl} alt="MarineCatch Africa" style={{ height, width: 'auto', display: 'block' }} />;
}
