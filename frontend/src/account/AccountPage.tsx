import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'

import { submitAuth, type Errors } from '../api/auth'
import styles from './Account.module.css'

function Field({ name, label, error, hint }: {
  name: 'email' | 'password' | 'password1' | 'password2'
  label: string
  error?: string
  hint?: string
}) {
  const email = name === 'email'
  return (
    <div>
      <label htmlFor={name}>{label}</label>
      <input id={name} name={name} required type={email ? 'email' : 'password'}
        autoComplete={email ? 'email' : name === 'password' ? 'current-password' : 'new-password'}
        aria-invalid={!!error} aria-describedby={hint || error ? name + '-help' : undefined} />
      <div id={name + '-help'}>
        {hint && <small>{hint}</small>}
        {error && <small role="alert">{error}</small>}
      </div>
    </div>
  )
}

export function AccountPage({ mode }: { mode: 'login' | 'register' }) {
  const register = mode === 'register'
  const { state } = useLocation()
  const [errors, setErrors] = useState<Errors>({})
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const title = register ? 'Załóż konto' : 'Zaloguj się'

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    const data = new FormData(form)
    const email = String(data.get('email')).trim()
    const password = String(data.get(register ? 'password1' : 'password'))
    const password2 = String(data.get('password2'))
    const terms = data.has('terms_accepted')
    const invalid: Errors = {}
    if (!email || !form.querySelector<HTMLInputElement>('#email')?.validity.valid)
      invalid.email = 'Podaj poprawny adres e-mail, np. imie@example.org.'
    if (!password) invalid[register ? 'password1' : 'password'] = 'Wpisz hasło.'
    else if (register && Array.from(password).length < 10) invalid.password1 = 'Wpisz co najmniej 10 znaków.'
    if (register && (!password2 || password !== password2)) invalid.password2 = 'Wpisz ponownie to samo hasło.'
    if (register && !terms) invalid.terms_accepted = 'Zaznacz zgodę, aby założyć konto.'
    setErrors(invalid)
    if (Object.keys(invalid).length) {
      form.querySelector<HTMLInputElement>('#' + Object.keys(invalid)[0])?.focus()
      return
    }
    setBusy(true)
    const result = await submitAuth(register
      ? { endpoint: 'registration', data: { email, password1: password, password2, terms_accepted: terms } }
      : { endpoint: 'login', data: { email, password } })
    setBusy(false)
    if (result.ok) setDone(true)
    else setErrors(result.errors)
  }

  async function logout() {
    setBusy(true)
    const result = await submitAuth({ endpoint: 'logout', data: {} })
    setBusy(false)
    if (result.ok) {
      setDone(false)
      setErrors({})
    } else setErrors(result.errors)
  }

  if (done) return (
    <main className={styles.card}>
      <h1 role="status">{register ? 'Sprawdź skrzynkę' : 'Logowanie powiodło się'}</h1>
      {register ? <>
        <p>Otwórz wiadomość z linkiem aktywacyjnym. Po potwierdzeniu adresu możesz się zalogować.</p>
        <Link to="/logowanie">Przejdź do logowania</Link>
      </> : <>
        {errors.general && <p role="alert">{errors.general}</p>}
        <button disabled={busy} onClick={logout}>{busy ? 'Wylogowywanie…' : 'Wyloguj się'}</button>
      </>}
    </main>
  )

  return (
    <main className={styles.card}>
      <title>{title} · Wdzpd</title>
      <h1>{title}</h1>
      {state?.activated && <p role="status">Konto jest aktywne. Możesz się zalogować.</p>}
      <form noValidate onSubmit={submit} aria-busy={busy}>
        <Field name="email" label="Adres e-mail" error={errors.email} />
        {register ? <>
          <Field name="password1" label="Hasło" error={errors.password1} hint="Minimum 10 znaków. Użyj także liter." />
          <Field name="password2" label="Powtórz hasło" error={errors.password2} />
          <div>
            <label className={styles.check}>
              <input type="checkbox" required name="terms_accepted" id="terms_accepted"
                aria-invalid={!!errors.terms_accepted} aria-describedby="terms-help" />
              Akceptuję regulamin i politykę prywatności.
            </label>
            <div id="terms-help">{errors.terms_accepted && <small role="alert">{errors.terms_accepted}</small>}</div>
          </div>
        </> : <Field name="password" label="Hasło" error={errors.password} />}
        {errors.general && <p role="alert">{errors.general}</p>}
        <button disabled={busy}>{busy ? 'Wysyłanie…' : title}</button>
      </form>
      {register
        ? <p>Masz już konto? <Link to="/logowanie">Zaloguj się</Link></p>
        : <p>Nie masz konta? <Link to="/rejestracja">Załóż konto</Link></p>}
    </main>
  )
}

export function Activation() {
  const { klucz } = useParams()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function activate() {
    if (!klucz || busy) return
    setBusy(true)
    setError('')
    const result = await submitAuth({ endpoint: 'registration/verify-email', data: { key: klucz } })
    if (result.ok) navigate('/logowanie', { replace: true, state: { activated: true } })
    else {
      setError(result.errors.general)
      setBusy(false)
    }
  }

  return (
    <main className={styles.card}>
      <h1>Potwierdź adres e-mail</h1>
      <p>Aktywuj konto, aby móc zapisywać się na akcje.</p>
      {error && <p role="alert">{error}</p>}
      <button onClick={activate} disabled={busy}>{busy ? 'Aktywowanie…' : 'Aktywuj konto'}</button>
    </main>
  )
}
