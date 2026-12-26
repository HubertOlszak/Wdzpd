import { apiUrl } from './client'

export type Errors = Record<string, string>
type Result = { ok: true } | { ok: false; errors: Errors }
type Request =
  | { endpoint: 'login'; data: { email: string; password: string } }
  | { endpoint: 'registration'; data: { email: string; password1: string; password2: string; terms_accepted: boolean } }
  | { endpoint: 'registration/verify-email'; data: { key: string } }
  | { endpoint: 'logout'; data: Record<string, never> }

function failure(message: string): Result {
  return { ok: false, errors: { general: message } }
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
    if (response.status === 204 && endpoint === 'logout') return { ok: true }
    const body = await response.json()
    if (response.ok) {
      if (endpoint === 'login' && !body?.user?.email) return failure(fallback)
      if (endpoint === 'registration' && response.status !== 201) return failure(fallback)
      return { ok: true }
    }
    if (response.status !== 400 && response.status !== 403) return failure(fallback)

    const errors: Errors = {}
    for (const [field, value] of Object.entries(body)) {
      const message = Array.isArray(value) ? value.join(' ') : value
      if (typeof message !== 'string' || !message) continue
      const name = Object.hasOwn(data, field) && field !== 'key' ? field : 'general'
      errors[name] = [errors[name], message].filter(Boolean).join(' ')
    }
    return Object.keys(errors).length ? { ok: false, errors } : failure(fallback)
  } catch {
    return failure(fallback)
  }
}
