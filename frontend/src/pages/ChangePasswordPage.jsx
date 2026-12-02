// Required password change after signing in with a temporary password.
// An account the Admin creates gets a generated password by email and must choose
// its own here before any dashboard opens. The server enforces the same rule
// (backend accounts/authentication.py): every other API call answers 403 until then.
import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Shield, Eye, EyeOff, KeyRound, LogOut } from 'lucide-react'
import { apiChangePassword, apiLogout, getRole, getToken, mustChangePassword, updateStoredUser } from '../api'
import '../style/LoginPage.css'

export default function ChangePasswordPage() {
  const navigate = useNavigate()
  const [showPass, setShowPass] = useState(false)
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (!getToken()) return <Navigate to="/login" replace />
  if (!mustChangePassword()) return <Navigate to={`/${getRole() || 'login'}`} replace />

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (next !== confirm) { setError('The new password and its confirmation do not match.'); return }
    if (next === current) { setError('Choose a password different from your temporary password.'); return }
    setLoading(true)
    try {
      const res = await apiChangePassword(current, next)
      updateStoredUser({ ...(res?.user || {}), must_change_password: false })
      navigate(`/${getRole()}`, { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const signOut = () => { apiLogout(); navigate('/login', { replace: true }) }

  return (
    <div className="login-page">
      <div className="login-left">
        <div className="login-left-inner">
          <div className="login-logo">
            <span className="lp-logo-icon"><Shield size={18} /></span>
            <div>
              <div className="lp-logo-name">E-Procurement</div>
              <div className="lp-logo-sub">Procurement System</div>
            </div>
          </div>
          <h1>Set your own password</h1>
          <p className="login-subtitle">
            You signed in with a temporary password. Choose a new password to finish setting up
            your account. The temporary password stops working once you do.
          </p>
          <form onSubmit={submit} className="login-form">
            <div className="form-group">
              <label htmlFor="cp-current">Temporary password (from your email)</label>
              <div className="pass-wrap">
                <input id="cp-current" type={showPass ? 'text' : 'password'} autoComplete="current-password"
                  value={current} onChange={e => setCurrent(e.target.value)} required />
                <button type="button" className="pass-toggle" onClick={() => setShowPass(!showPass)}
                  aria-label={showPass ? 'Hide passwords' : 'Show passwords'} aria-pressed={showPass}>
                  {showPass ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>
            <div className="form-group">
              <label htmlFor="cp-new">New password</label>
              <input id="cp-new" type={showPass ? 'text' : 'password'} autoComplete="new-password"
                value={next} onChange={e => setNext(e.target.value)} required minLength={8} />
              <span className="login-hint">At least 8 characters. Avoid common words and all-number passwords.</span>
            </div>
            <div className="form-group">
              <label htmlFor="cp-confirm">Confirm new password</label>
              <input id="cp-confirm" type={showPass ? 'text' : 'password'} autoComplete="new-password"
                value={confirm} onChange={e => setConfirm(e.target.value)} required />
            </div>
            {error && <div className="login-error" role="alert"><span>{error}</span></div>}
            <button type="submit" className="login-submit" disabled={loading}>
              <KeyRound size={16} aria-hidden="true" /> {loading ? 'Saving…' : 'Save new password'}
            </button>
            <button type="button" className="login-other" onClick={signOut}>
              <LogOut size={16} aria-hidden="true" /> Sign out
            </button>
          </form>
        </div>
      </div>
      <div className="login-right">
        <div className="login-right-inner">
          <div className="login-quote-icon"><Shield size={32} /></div>
          <blockquote>
            "Your account, your password. Temporary credentials are only for your first sign-in."
          </blockquote>
        </div>
      </div>
    </div>
  )
}
