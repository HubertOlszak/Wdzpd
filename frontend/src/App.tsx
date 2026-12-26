import { useEffect, useState } from 'react'
import { BrowserRouter, Link, NavLink, Route, Routes } from 'react-router'

import { fetchHealth, type Health } from './api/health'
import { AccountPage, Activation } from './account/AccountPage'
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
      <div className={styles.shell}>
        <header>
          <nav aria-label="Nawigacja główna">
            <Link to="/" className={styles.brand}>Wdzpd</Link>
            <NavLink to="/logowanie">Zaloguj się</NavLink>
            <NavLink to="/rejestracja">Załóż konto</NavLink>
          </nav>
        </header>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/logowanie" element={<AccountPage key="login" mode="login" />} />
          <Route path="/rejestracja" element={<AccountPage key="register" mode="register" />} />
          <Route path="/aktywacja/:klucz" element={<Activation />} />
          <Route path="*" element={<main><h1>Nie znaleziono strony</h1><Link to="/">Strona główna</Link></main>} />
        </Routes>
      </div>
    </BrowserRouter>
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
