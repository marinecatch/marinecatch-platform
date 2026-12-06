// src/pages/Login.jsx
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Mail, Lock, ArrowRight } from 'lucide-react';
import { color, font, radius, shadow, LogoMark, Button } from '@marinecatch/design-system';

export default function Login() {
  const [email, setEmail]       = useState('');
  const [password, setPassword] = useState('');
  const [error, setError]       = useState('');
  const [loading, setLoading]   = useState(false);
  const { login }               = useAuth();
  const navigate                = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(''); setLoading(true);
    try {
      await login(email, password);
      navigate('/');
    } catch {
      setError('Invalid email or password. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const inputStyle = {
    width: '100%', padding: '11px 12px 11px 38px', border: `1px solid ${color.border}`,
    borderRadius: radius.md, fontSize: 14, boxSizing: 'border-box', outline: 'none',
    fontFamily: font.body, color: color.text, transition: 'border-color 0.15s ease',
  };

  return (
    <div className="mc-login-shell" style={{
      minHeight: '100vh', display: 'flex', fontFamily: font.body,
      background: `linear-gradient(135deg, ${color.ink} 0%, ${color.primary} 100%)`,
    }}>
      <style>{`
        @media (max-width: 860px) {
          .mc-login-shell { flex-direction: column; }
          .mc-login-left, .mc-login-right { box-sizing: border-box; }
          .mc-login-left { padding: 36px 24px 28px !important; min-height: 0 !important; }
          .mc-login-left-stats { display: none !important; }
          .mc-login-right { width: 100% !important; box-shadow: none !important; padding: 32px 24px !important; }
        }
      `}</style>
      {/* Left panel — branding */}
      <div className="mc-login-left" style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: '60px 80px', color: '#fff', minWidth: 0 }}>
        <div style={{ marginBottom: 48 }}>
          <LogoMark height={34} onDark showWordmark />
        </div>
        <div style={{ fontFamily: font.display, fontSize: 38, fontWeight: 800, lineHeight: 1.25, marginBottom: 16, letterSpacing: '-0.015em' }}>
          Seafood Supply Chain<br/>Infrastructure
        </div>
        <div style={{ fontSize: 15, opacity: 0.72, lineHeight: 1.8, maxWidth: 420 }}>
          Digital infrastructure for African seafood trade — connecting fishers, buyers, processors and exporters across the blue economy.
        </div>
        <div className="mc-login-left-stats" style={{ marginTop: 48, display: 'flex', gap: 40 }}>
          {[['18+', 'Tables'], ['34', 'BMU Records'], ['7', 'Landing Sites']].map(([val, lbl]) => (
            <div key={lbl}>
              <div style={{ fontFamily: font.display, fontSize: 30, fontWeight: 800, color: color.accentBlue }}>{val}</div>
              <div style={{ fontSize: 12, opacity: 0.6, marginTop: 4 }}>{lbl}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Right panel — login form */}
      <div className="mc-login-right" style={{ width: 480, background: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 48, boxShadow: shadow.lg, flexShrink: 0 }}>
        <div style={{ width: '100%', maxWidth: 360 }}>
          <div style={{ marginBottom: 28 }}>
            <LogoMark height={28} showWordmark={false} />
          </div>
          <div style={{ fontFamily: font.display, fontSize: 22, fontWeight: 800, color: color.ink, marginBottom: 6, letterSpacing: '-0.01em' }}>
            Operations Login
          </div>
          <div style={{ fontSize: 13.5, color: color.textMuted, marginBottom: 32 }}>
            Sign in to the MarineCatch operations dashboard
          </div>

          <form onSubmit={handleSubmit}>
            <div style={{ marginBottom: 16 }}>
              <label style={{ display: 'block', fontSize: 11.5, fontWeight: 700, marginBottom: 6, color: color.textMuted, textTransform: 'uppercase', letterSpacing: '0.06em' }}>Email</label>
              <div style={{ position: 'relative' }}>
                <Mail size={16} color={color.textFaint} style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)' }} />
                <input type="email" value={email} onChange={e => setEmail(e.target.value)}
                  style={inputStyle}
                  placeholder="admin@marinecatch.co.ke" required />
              </div>
            </div>

            <div style={{ marginBottom: 24 }}>
              <label style={{ display: 'block', fontSize: 11.5, fontWeight: 700, marginBottom: 6, color: color.textMuted, textTransform: 'uppercase', letterSpacing: '0.06em' }}>Password</label>
              <div style={{ position: 'relative' }}>
                <Lock size={16} color={color.textFaint} style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)' }} />
                <input type="password" value={password} onChange={e => setPassword(e.target.value)}
                  style={inputStyle}
                  placeholder="Password" required />
              </div>
            </div>

            {error && (
              <div style={{ background: color.dangerBg, border: `1px solid ${color.dangerBg}`, color: color.danger, padding: '10px 14px', borderRadius: radius.md, fontSize: 13, marginBottom: 16 }}>
                {error}
              </div>
            )}

            <Button type="submit" disabled={loading} style={{ width: '100%', padding: '12px' }}>
              {loading ? 'Signing in...' : <>Sign In <ArrowRight size={16} /></>}
            </Button>
          </form>

          <div style={{ marginTop: 32, paddingTop: 24, borderTop: `1px solid ${color.border}`, fontSize: 12, color: color.textFaint, textAlign: 'center' }}>
            MarineCatch Africa © 2026 · Kwale County, Kenya
          </div>
        </div>
      </div>
    </div>
  );
}
