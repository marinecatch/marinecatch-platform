// src/pages/Login.jsx
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { register as apiRegister } from '../services/api';
import { Mail, Lock, ArrowRight } from 'lucide-react';
import { color, font, radius, shadow, LogoMark, Button, inputStyle } from '@marinecatch/design-system';

export default function Login() {
  const [mode, setMode]         = useState('login'); // 'login' | 'register'
  const [email, setEmail]       = useState('');
  const [password, setPassword] = useState('');
  const [name, setName]         = useState('');
  const [phone, setPhone]       = useState('');
  const [location, setLocation] = useState('');
  const [role, setRole]         = useState('fisher');
  const [error, setError]       = useState('');
  const [info, setInfo]         = useState('');
  const [loading, setLoading]   = useState(false);
  const { login }               = useAuth();
  const navigate                = useNavigate();

  const fieldStyle = { ...inputStyle, marginBottom: 12, padding: '10px 14px' };

  const handleLogin = async (e) => {
    e.preventDefault();
    setError(''); setLoading(true);
    try {
      await login(email, password);
      navigate('/');
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Invalid email or password.');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError(''); setInfo(''); setLoading(true);
    try {
      await apiRegister({ name, email, phone, password, role, location });
      setInfo('Account created — you can now log in below.');
      setMode('login');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not create account. Check your details and try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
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
      <div className="mc-login-shell" style={{ display: 'flex', width: '100%' }}>
        <div className="mc-login-left" style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: '60px 80px', color: '#fff', minWidth: 0 }}>
          <div style={{ marginBottom: 48 }}>
            <LogoMark height={34} onDark showWordmark />
          </div>
          <div style={{ fontFamily: font.display, fontSize: 36, fontWeight: 800, lineHeight: 1.25, marginBottom: 16, letterSpacing: '-0.015em' }}>
            Fisher & Supplier<br/>Portal
          </div>
          <div style={{ fontSize: 15, opacity: 0.72, lineHeight: 1.8, maxWidth: 420 }}>
            Log your catch, track payments, and see live market prices — straight from your landing site.
          </div>
        </div>

        <div className="mc-login-right" style={{ width: 440, background: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 48, boxShadow: shadow.lg, flexShrink: 0 }}>
          <div style={{ width: '100%', maxWidth: 360 }}>
            <div style={{ marginBottom: 28 }}>
              <LogoMark height={28} showWordmark={false} />
            </div>
            <div style={{ fontFamily: font.display, fontSize: 22, fontWeight: 800, color: color.ink, marginBottom: 6, letterSpacing: '-0.01em' }}>
              {mode === 'login' ? 'Welcome Back' : 'Create Your Account'}
            </div>
            <div style={{ fontSize: 13.5, color: color.textMuted, marginBottom: 28 }}>
              {mode === 'login' ? 'Sign in to your fisher or supplier account' : 'Join the MarineCatch fisher network'}
            </div>

            {error && <div style={{ background: color.dangerBg, color: color.danger, padding: '10px 14px', borderRadius: radius.md, fontSize: 13, marginBottom: 16 }}>{error}</div>}
            {info && <div style={{ background: color.successBg, color: color.success, padding: '10px 14px', borderRadius: radius.md, fontSize: 13, marginBottom: 16 }}>{info}</div>}

            {mode === 'login' ? (
              <form onSubmit={handleLogin}>
                <input type="email" placeholder="Email" value={email} onChange={e => setEmail(e.target.value)} required style={fieldStyle} />
                <input type="password" placeholder="Password" value={password} onChange={e => setPassword(e.target.value)} required style={fieldStyle} />
                <Button type="submit" disabled={loading} style={{ width: '100%', padding: '12px', marginTop: 4 }}>
                  {loading ? 'Logging in...' : <>Log In <ArrowRight size={16} /></>}
                </Button>
                <div style={{ textAlign: 'center', marginTop: 16, fontSize: 13, color: color.textMuted }}>
                  New here? <button type="button" onClick={() => { setMode('register'); setError(''); }} style={{ background: 'none', border: 'none', color: color.primary, fontWeight: 600, cursor: 'pointer' }}>Create an account</button>
                </div>
              </form>
            ) : (
              <form onSubmit={handleRegister}>
                <input placeholder="Full name" value={name} onChange={e => setName(e.target.value)} required style={fieldStyle} />
                <input type="email" placeholder="Email" value={email} onChange={e => setEmail(e.target.value)} required style={fieldStyle} />
                <input placeholder="Phone (e.g. 2547XXXXXXXX)" value={phone} onChange={e => setPhone(e.target.value)} required style={fieldStyle} />
                <input placeholder="Landing site / location" value={location} onChange={e => setLocation(e.target.value)} style={fieldStyle} />
                <select value={role} onChange={e => setRole(e.target.value)} style={fieldStyle}>
                  <option value="fisher">Fisher</option>
                  <option value="supplier">Supplier / Trader</option>
                </select>
                <input type="password" placeholder="Password (min 8 chars, letters + numbers)" value={password} onChange={e => setPassword(e.target.value)} required style={fieldStyle} />
                <Button type="submit" disabled={loading} style={{ width: '100%', padding: '12px', marginTop: 4 }}>
                  {loading ? 'Creating account...' : 'Create Account'}
                </Button>
                <div style={{ textAlign: 'center', marginTop: 16, fontSize: 13, color: color.textMuted }}>
                  Already have an account? <button type="button" onClick={() => { setMode('login'); setError(''); }} style={{ background: 'none', border: 'none', color: color.primary, fontWeight: 600, cursor: 'pointer' }}>Log in</button>
                </div>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
