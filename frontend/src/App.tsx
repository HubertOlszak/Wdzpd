import { useEffect, useRef, useState } from 'react'
import { BrowserRouter, Link, Navigate, NavLink, Route, Routes, useNavigate } from 'react-router'

import { fetchHealth, type Health } from './api/health'
import { AccountPage, Activation, ResendActivation } from './account/AccountPage'
import { NewPassword, PasswordResetComplete, RequestPasswordReset } from './account/PasswordReset'
import { GoogleCallback } from './account/GoogleSignIn'
import { fetchAccount, submitAuth, type Account } from './api/auth'
import styles from './account/Account.module.css'

type BackendState = Health | 'checking' | 'unreachable'

const messages: Record<BackendState, string> = {
  checking: 'Sprawdzam backend…',
  ok: 'Backend działa i ma połączenie z bazą.',
  'database-error': 'Backend działa, ale nie ma połączenia z bazą.',
  unreachable: 'Backend nie odpowiada.',
}

export function App() {
  return (
    <BrowserRouter>
      <AccountNavigation />
    </BrowserRouter>
  )
}

function AccountNavigation() {
  const [account, setAccount] = useState<Account | null>()
  const [sessionError, setSessionError] = useState('')
  const [loggingOut, setLoggingOut] = useState(false)
  const [sessionRevision, setSessionRevision] = useState(0)
  const sessionRequest = useRef<AbortController | null>(null)
  const navigate = useNavigate()

  useEffect(() => {
    const controller = new AbortController()
    sessionRequest.current = controller
    fetchAccount(controller.signal)
      .then(user => { if (!controller.signal.aborted) setAccount(user) })
      .catch(() => {
        if (!controller.signal.aborted) {
          setAccount(null)
          setSessionError('Nie udało się sprawdzić sesji. Możesz spróbować się zalogować.')
        }
      })
    return () => controller.abort()
  }, [sessionRevision])

  async function logout() {
    if (loggingOut) return
    setLoggingOut(true)
    setSessionError('')
    const result = await submitAuth({ endpoint: 'logout', data: {} })
    setLoggingOut(false)
    if (!result.ok) {
      setSessionError(result.errors.general)
      return
    }
    setAccount(null)
    navigate('/logowanie', { replace: true })
  }

  function onLogin(user: Account) {
    sessionRequest.current?.abort()
    setSessionError('')
    setAccount(user)
    navigate('/konto', { replace: true })
  }

  function onPasswordReset() {
    setAccount(undefined)
    setSessionError('')
    setSessionRevision(revision => revision + 1)
  }

  return (
    <div className={styles.shell}>
        <header>
          <nav aria-label="Nawigacja główna">
            <Link to="/" className={styles.brand}>Wdzpd</Link>
            {account ? <>
              <NavLink to="/konto">Moje konto</NavLink>
              <button type="button" className={styles.logout} disabled={loggingOut} onClick={logout}>
                {loggingOut ? 'Wylogowywanie…' : 'Wyloguj się'}
              </button>
            </> : account === null && <>
              <NavLink to="/logowanie">Zaloguj się</NavLink>
              <NavLink to="/rejestracja">Załóż konto</NavLink>
            </>}
          </nav>
        </header>
        {sessionError && <p className={styles.sessionError} role="alert">{sessionError}</p>}
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/logowanie" element={account ? <Navigate to="/konto" replace /> :
            <AccountPage key="login" mode="login" onLogin={onLogin} checkingSession={account === undefined} />} />
          <Route path="/logowanie/google" element={<GoogleCallback onLogin={onLogin} checkingSession={account === undefined} />} />
          <Route path="/rejestracja" element={account ? <Navigate to="/konto" replace /> :
            <AccountPage key="register" mode="register" onLogin={onLogin} checkingSession={account === undefined} />} />
          <Route path="/konto" element={account ? <main className={styles.card}>
            <title>Moje konto · Wdzpd</title>
            <h1>Moje konto</h1>
            <p>Zalogowano jako {account.email}.</p>
            <Link to="/">Wróć na stronę główną</Link>
          </main> : account === null ? <Navigate to="/logowanie" replace state={{ signInRequired: true }} /> :
            <main><p role="status">Sprawdzam sesję…</p></main>} />
          <Route path="/aktywacja/:klucz" element={<Activation />} />
          <Route path="/ponow-aktywacje" element={<ResendActivation />} />
          <Route path="/reset-hasla" element={<RequestPasswordReset />} />
          <Route path="/nowe-haslo/:uid?/:token?" element={<NewPassword onReset={onPasswordReset} />} />
          <Route path="/reset-hasla/gotowe" element={<PasswordResetComplete />} />
          <Route path="*" element={<main><h1>Nie znaleziono strony</h1><Link to="/">Strona główna</Link></main>} />
        </Routes>
    </div>
  )
}

function Home() {
  const [backend, setBackend] = useState<BackendState>('checking')

  useEffect(() => {
    const controller = new AbortController()

    fetchHealth(controller.signal)
      .then(setBackend)
      .catch(() => {
        if (!controller.signal.aborted) setBackend('unreachable')
      })

    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>System do zarządzania wolontariatem i akcjami społecznymi</h1>
      <p role="status">{messages[backend]}</p>
    </main>
  )
}
