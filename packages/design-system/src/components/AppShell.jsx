import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Menu, X, LogOut } from 'lucide-react';
import { color, font } from '../tokens.js';
import { LogoMark } from './Logo.jsx';

/**
 * Shared app shell: fixed dark sidebar on desktop, slide-in drawer on
 * mobile (<900px, see shell.css). Each app supplies its own nav structure,
 * portal label and user/logout wiring — the chrome itself is identical
 * across admin/fisher/buyer so the three apps feel like one platform.
 *
 * navSections: [{ label?, items: [{ path, label, icon, badge? }] }]
 */
export function AppShell({ navSections, portalLabel, user, userLabel, onLogout, title, subtitle, headerAction, children }) {
  const [open, setOpen] = useState(false);
  const location = useLocation();

  const closeAndNavigate = () => setOpen(false);

  return (
    <div className="mc-shell" style={{ background: color.bg, fontFamily: font.body }}>
      <div className={`mc-overlay ${open ? 'mc-overlay-open' : ''}`} onClick={() => setOpen(false)} />

      <aside className={`mc-sidebar ${open ? 'mc-sidebar-open' : ''}`} style={{ background: color.ink }}>
        <div style={{ padding: '22px 20px 18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <LogoMark height={26} onDark showWordmark={false} />
          <div style={{ lineHeight: 1 }}>
            <div style={{ fontFamily: font.display, fontWeight: 700, fontSize: 14, color: '#fff' }}>MarineCatch</div>
            <div style={{ fontSize: 10.5, color: color.textOnInkMuted, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase' }}>{portalLabel}</div>
          </div>
          <button onClick={() => setOpen(false)} className="mc-sidebar-close" style={{ background: 'none', border: 'none', color: color.textOnInkMuted, cursor: 'pointer', marginLeft: 'auto' }}>
            <X size={20} />
          </button>
        </div>

        <nav style={{ padding: '4px 10px' }}>
          {navSections.map((section, si) => (
            <div key={si} style={{ marginBottom: 14 }}>
              {section.label && (
                <div style={{ fontSize: 10.5, fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'rgba(242,246,252,0.35)', padding: '8px 12px 4px' }}>
                  {section.label}
                </div>
              )}
              {section.items.map(item => {
                const active = location.pathname === item.path;
                const Icon = item.icon;
                return (
                  <Link key={item.path} to={item.path} onClick={closeAndNavigate} className="mc-navlink" style={{
                    display: 'flex', alignItems: 'center', gap: 10, padding: '9px 12px', borderRadius: 8,
                    marginBottom: 2, textDecoration: 'none', fontSize: 13.5, fontWeight: active ? 700 : 500,
                    color: active ? '#fff' : color.textOnInkMuted,
                    background: active ? 'linear-gradient(90deg, rgba(238,57,105,0.22), rgba(238,57,105,0.06))' : 'transparent',
                    borderLeft: active ? `3px solid ${color.accent}` : '3px solid transparent',
                  }}>
                    {Icon && <Icon size={16} />}
                    <span style={{ flex: 1 }}>{item.label}</span>
                    {item.badge ? (
                      <span style={{ background: color.accent, color: '#fff', fontSize: 10, fontWeight: 700, borderRadius: 10, padding: '1px 6px' }}>
                        {item.badge}
                      </span>
                    ) : null}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        <div style={{ position: 'sticky', bottom: 0, padding: 14, borderTop: '1px solid rgba(242,246,252,0.08)', background: color.ink }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 10px' }}>
            <div style={{
              width: 32, height: 32, borderRadius: '50%', background: color.primary, color: '#fff',
              display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: 13, flexShrink: 0,
            }}>
              {(userLabel || user?.name || '?').slice(0, 1).toUpperCase()}
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 12.5, fontWeight: 600, color: '#fff', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {userLabel || user?.name}
              </div>
            </div>
            <button onClick={onLogout} title="Log out" style={{ background: 'none', border: 'none', color: color.textOnInkMuted, cursor: 'pointer', padding: 4 }}>
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      <div className="mc-main">
        <div className="mc-topbar-mobile" style={{ background: color.ink, padding: '14px 16px', alignItems: 'center', gap: 12 }}>
          <button onClick={() => setOpen(true)} style={{ background: 'none', border: 'none', color: '#fff', cursor: 'pointer', display: 'flex' }}>
            <Menu size={22} />
          </button>
          <LogoMark height={22} onDark />
        </div>

        <main style={{ maxWidth: 1280, margin: '0 auto', padding: '28px 28px 48px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: 24, flexWrap: 'wrap', gap: 12 }}>
            <div>
              <h1 style={{ fontFamily: font.display, fontSize: 24, fontWeight: 800, color: color.ink, margin: 0, letterSpacing: '-0.015em' }}>{title}</h1>
              {subtitle && <div style={{ fontSize: 13.5, color: color.textMuted, marginTop: 4 }}>{subtitle}</div>}
            </div>
            {headerAction}
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}
