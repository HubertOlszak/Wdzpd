import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'

import type { Account } from '../api/auth'
import { completeGoogleSignIn, prepareGoogleSignIn } from '../api/googleAuth'
import styles from './Account.module.css'

export function GoogleSignIn({ disabled }: { disabled: boolean }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function signIn() {
    if (busy || disabled) return
    setBusy(true)
    setError('')
    try {
      const url = await prepareGoogleSignIn()
      window.location.assign(url.href)
    } catch {
      setError('Logowanie przez Google jest teraz niedostępne. Spróbuj ponownie lub zaloguj się e-mailem.')
      setBusy(false)
    }
  }

  return (
    <div className={styles.google} aria-busy={busy}>
      <button type="button" className={styles.googleButton} disabled={disabled || busy}
        aria-describedby="google-terms" onClick={signIn}>
        {busy ? 'Łączenie z Google…' : 'Kontynuuj z Google'}
      </button>
      <p id="google-terms">Kontynuując z Google, akceptujesz regulamin i politykę prywatności.</p>
      {error && <p role="alert">{error}</p>}
    </div>
  )
}

export function GoogleCallback({ onLogin, checkingSession }: {
  onLogin: (account: Account) => void
  checkingSession: boolean
}) {
  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  const attempt = useRef<ReturnType<typeof completeGoogleSignIn> | null>(null)

  useEffect(() => {
    // Zachowaj parametry w routerze, ale usuń je z paska przed wymianą kodu.
    if (window.location.search) window.history.replaceState(window.history.state, '', pathname)
    if (checkingSession) return
    if (!attempt.current) {
      attempt.current = completeGoogleSignIn(search)
    }

    let active = true
    void attempt.current.then(result => {
      if (!active) return
      if (result.account) onLogin(result.account)
      else navigate('/logowanie', { replace: true, state: { googleError: result.error } })
    })
    return () => { active = false }
  }, [checkingSession, navigate, onLogin, pathname, search])

  return (
    <main className={styles.card}>
      <meta name="referrer" content="no-referrer" />
      <title>Logowanie przez Google · Wdzpd</title>
      <h1>Logowanie przez Google</h1>
      <p role="status">Kończymy logowanie…</p>
    </main>
  )
}
