import { submitAuth } from './auth'
import { apiUrl } from './client'

const storageKey = 'wdzpd.google-sign-in'
const attemptLifetimeMs = 10 * 60 * 1000
const startError = 'Logowanie przez Google jest teraz niedostępne. Spróbuj ponownie lub zaloguj się e-mailem.'
const invalidAttempt = 'Nie udało się potwierdzić próby logowania przez Google. Rozpocznij logowanie ponownie.'

export async function prepareGoogleSignIn(): Promise<URL> {
  const response = await fetch(apiUrl('/api/v1/auth/google/'), {
    cache: 'no-store',
    credentials: 'include',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) throw new Error(startError)

  const data = await response.json()
  if (typeof data?.authorization_url !== 'string' || typeof data?.state !== 'string' || !data.state) {
    throw new Error(startError)
  }
  const url = new URL(data.authorization_url)
  const states = url.searchParams.getAll('state')
  if (url.origin !== 'https://accounts.google.com' || url.username || url.password ||
    !['/o/oauth2/auth', '/o/oauth2/v2/auth'].includes(url.pathname) ||
    states.length !== 1 || states[0] !== data.state) {
    throw new Error(startError)
  }

  sessionStorage.setItem(storageKey, JSON.stringify({ state: data.state, startedAt: Date.now() }))
  return url
}

function consumeAttempt(search: URLSearchParams) {
  try {
    const stored = sessionStorage.getItem(storageKey)
    sessionStorage.removeItem(storageKey)
    if (!stored) return false
    const attempt = JSON.parse(stored)
    const states = search.getAll('state')
    return typeof attempt?.state === 'string' && attempt.state.length > 0 &&
      typeof attempt.startedAt === 'number' && attempt.startedAt <= Date.now() &&
      Date.now() - attempt.startedAt <= attemptLifetimeMs &&
      states.length === 1 && states[0] === attempt.state
  } catch {
    return false
  }
}

export async function completeGoogleSignIn(query: string) {
  const search = new URLSearchParams(query)
  if (!consumeAttempt(search)) return { error: invalidAttempt }
  if (search.has('error')) {
    return {
      error: search.get('error') === 'access_denied'
        ? 'Logowanie przez Google zostało anulowane.'
        : 'Google nie ukończyło logowania. Spróbuj ponownie.',
    }
  }
  const codes = search.getAll('code')
  if (codes.length !== 1 || !codes[0]) return { error: invalidAttempt }

  const result = await submitAuth({ endpoint: 'google', data: { code: codes[0] } })
  if (result.ok && result.account) return { account: result.account }
  return {
    error: (!result.ok && result.errors.general) ||
      'Nie udało się zalogować przez Google. Rozpocznij logowanie ponownie.',
  }
}
