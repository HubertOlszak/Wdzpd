import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router'

import { submitAuth, type Errors } from '../api/auth'
import styles from './Account.module.css'
import { Field } from './Field'

export function RequestPasswordReset() {
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const [errors, setErrors] = useState<Errors>({})

  async function sendLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const input = event.currentTarget.elements.namedItem('email')
    if (!(input instanceof HTMLInputElement)) return
    if (!input.validity.valid) {
      setErrors({ email: 'Podaj poprawny adres e-mail.' })
      input.focus()
      return
    }

    setBusy(true)
    setErrors({})
    const result = await submitAuth({ endpoint: 'password/reset', data: { email: input.value.trim() } })
    setBusy(false)
    if (result.ok) setSent(true)
    else setErrors(result.errors)
  }

  return (
    <main className={styles.card}>
      <title>Zresetuj hasło · Wdzpd</title>
      <h1>Zresetuj hasło</h1>
      {sent ? <p role="status">Jeśli konto z tym adresem istnieje, wyślemy Ci link do zmiany hasła.</p>
        : <form noValidate onSubmit={sendLink} aria-busy={busy}>
          <Field name="email" label="Adres e-mail" error={errors.email} />
          {errors.general && <p role="alert">{errors.general}</p>}
          <button disabled={busy}>{busy ? 'Wysyłanie…' : 'Wyślij link'}</button>
        </form>}
      <p className={styles.help}><Link to="/logowanie">Wróć do logowania</Link></p>
    </main>
  )
}

export function NewPassword({ onReset }: { onReset: () => void }) {
  const { uid, token } = useParams()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [invalidLink, setInvalidLink] = useState(false)
  const canSetPassword = !!uid && !!token && !invalidLink

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !uid || !token || invalidLink) return
    const form = event.currentTarget
    const data = new FormData(form)
    const password = String(data.get('new_password1') ?? '')
    const confirmation = String(data.get('new_password2') ?? '')
    const validation: Errors = {}
    if (Array.from(password).length < 10) validation.new_password1 = 'Wpisz co najmniej 10 znaków.'
    if (!confirmation || confirmation !== password) validation.new_password2 = 'Wpisz ponownie to samo hasło.'
    setErrors(validation)
    if (validation.new_password1 || validation.new_password2) {
      const field = form.elements.namedItem(validation.new_password1 ? 'new_password1' : 'new_password2')
      if (field instanceof HTMLInputElement) field.focus()
      return
    }

    setBusy(true)
    const result = await submitAuth({
      endpoint: 'password/reset/confirm',
      data: { uid, token, new_password1: password, new_password2: confirmation },
    })
    setBusy(false)
    if (result.ok) {
      onReset()
      navigate('/reset-hasla/gotowe', { replace: true, state: { passwordReset: true } })
    } else if (result.invalidResetLink) {
      setInvalidLink(true)
    } else {
      setErrors(result.errors)
    }
  }

  return (
    <main className={styles.card}>
      <title>Ustaw nowe hasło · Wdzpd</title>
      <meta name="referrer" content="no-referrer" />
      <h1>Ustaw nowe hasło</h1>
      {canSetPassword ? <form noValidate onSubmit={savePassword} aria-busy={busy}>
        <Field name="new_password1" label="Nowe hasło" error={errors.new_password1}
          hint="Użyj co najmniej 10 znaków i nie wpisuj samych cyfr." />
        <Field name="new_password2" label="Powtórz nowe hasło" error={errors.new_password2} />
        {errors.general && <p role="alert">{errors.general}</p>}
        <button disabled={busy}>{busy ? 'Zapisywanie…' : 'Zapisz nowe hasło'}</button>
      </form> : <p role="alert">Link jest nieprawidłowy lub wygasł.</p>}
      <p className={styles.help}><Link to="/reset-hasla">Poproś o nowy link</Link></p>
    </main>
  )
}

export function PasswordResetComplete() {
  const { state } = useLocation()
  if (state?.passwordReset !== true) return <Navigate to="/reset-hasla" replace />
  return (
    <main className={styles.card}>
      <title>Hasło zmienione · Wdzpd</title>
      <h1>Hasło zostało zmienione</h1>
      <p role="status">Możesz zalogować się przy użyciu nowego hasła.</p>
      <Link to="/logowanie">Przejdź do logowania</Link>
    </main>
  )
}
