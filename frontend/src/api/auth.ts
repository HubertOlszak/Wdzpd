import { apiUrl } from './client'

export type Errors = Record<string, string>
export type Account = { email: string; is_staff: boolean }
type Failure = { ok: false; errors: Errors; invalidResetLink?: true }
type Result = { ok: true; account?: Account } | Failure
type Request =
  | { endpoint: 'login'; data: { email: string; password: string } }
  | { endpoint: 'google'; data: { code: string } }
  | { endpoint: 'registration'; data: { email: string; password1: string; password2: string; terms_accepted: boolean } }
  | { endpoint: 'registration/verify-email'; data: { key: string } }
  | { endpoint: 'registration/resend-email'; data: { email: string } }
  | { endpoint: 'password/reset'; data: { email: string } }
  | { endpoint: 'password/reset/confirm'; data: { uid: string; token: string; new_password1: string; new_password2: string } }
  | { endpoint: 'logout'; data: Record<string, never> }

function failure(message: string): Failure {
  return { ok: false, errors: { general: message } }
}

function readAccount(value: unknown): Account | null {
  if (!value || typeof value !== 'object' || !('email' in value)) return null
  if (typeof value.email !== 'string' || !value.email) return null
  return { email: value.email, is_staff: 'is_staff' in value && value.is_staff === true }
}

export async function fetchAccount(signal: AbortSignal): Promise<Account | null> {
  const response = await fetch(apiUrl('/api/v1/auth/user/'), {
    credentials: 'include',
    headers: { Accept: 'application/json' },
    signal,
  })
  if (response.status === 401) return null
  if (!response.ok) throw new Error('Nie udało się sprawdzić sesji.')
  const account = readAccount(await response.json())
  if (!account) throw new Error('Nie udało się odczytać danych sesji.')
  return account
}

export async function submitAuth({ endpoint, data }: Request): Promise<Result> {
  const fallback = 'Nie udało się połączyć z serwerem. Spróbuj ponownie.'
  try {
    const response = await fetch(apiUrl(`/api/v1/auth/${endpoint}/`), {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
    if (response.status === 429) return failure('Zbyt wiele prób. Odczekaj chwilę i spróbuj ponownie.')
    if (response.status === 404 && endpoint === 'registration/verify-email') {
      return failure('Link aktywacyjny jest nieprawidłowy lub wygasł. Sprawdź najnowszą wiadomość.')
    }
    if (endpoint === 'logout' && (response.ok || response.status === 401)) return { ok: true }
    const body = await response.json()
    if (response.ok) {
      if (endpoint === 'login' || endpoint === 'google') {
        const account = readAccount(body?.user)
        return account ? { ok: true, account } : failure(fallback)
      }
      if (endpoint === 'registration' && response.status !== 201) return failure(fallback)
      return { ok: true }
    }
    if (response.status !== 400 && response.status !== 403) return failure(fallback)

    if (endpoint === 'password/reset/confirm' && response.status === 400 &&
        body && (Object.hasOwn(body, 'uid') || Object.hasOwn(body, 'token'))) {
      return { ok: false, errors: {}, invalidResetLink: true }
    }

    const errors: Errors = {}
    for (const [field, value] of Object.entries(body)) {
      const message = Array.isArray(value) ? value.join(' ') : value
      if (typeof message !== 'string' || !message) continue
      const name = Object.hasOwn(data, field) && field !== 'key' && field !== 'code' ? field : 'general'
      errors[name] = [errors[name], message].filter(Boolean).join(' ')
    }
    return Object.keys(errors).length ? { ok: false, errors } : failure(fallback)
  } catch {
    return failure(fallback)
  }
}
