import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'

import { App } from '../App'
import { prepareGoogleSignIn } from '../api/googleAuth'

const endpoint = '/api/v1/auth/google/'
const state = 'stan-proby'
const callback = '/logowanie/google'
const googleUrl = `https://accounts.google.com/o/oauth2/v2/auth?state=${state}`

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  sessionStorage.clear()
  history.replaceState(null, '', '/')
})

async function prepareCallback(search: string, response = Response.json({ user: { email: 'test@example.org' } })) {
  const post = vi.fn(() => Promise.resolve(response))
  vi.stubGlobal('fetch', vi.fn((url: string, options?: RequestInit) => {
    if (url === endpoint && options?.method !== 'POST') {
      return Promise.resolve(Response.json({ authorization_url: googleUrl, state }))
    }
    if (url === '/api/v1/auth/user/' || url === '/api/v1/auth/token/refresh/') {
      return Promise.resolve(new Response(null, { status: 401 }))
    }
    expect(url).toBe(endpoint)
    expect(location.search).toBe('')
    expect(options).toMatchObject({
      method: 'POST', credentials: 'include', body: JSON.stringify({ code: 'test-code' }),
    })
    return post()
  }))
  expect((await prepareGoogleSignIn()).href).toBe(googleUrl)
  history.replaceState(null, '', callback + search)
  return post
}

test('powrót z Google przekazuje kod tylko raz i otwiera konto nawet w StrictMode', async () => {
  const post = await prepareCallback(`?code=test-code&state=${state}`)
  render(<StrictMode><App /></StrictMode>)
  expect(await screen.findByText('Zalogowano jako test@example.org.')).toBeVisible()
  expect(location.pathname).toBe('/konto')
  expect(post).toHaveBeenCalledTimes(1)
  expect(sessionStorage.length).toBe(0)
})

test.each([
  ['niezgodny stan', '?code=test-code&state=inny'],
  ['brak stanu', '?code=test-code'],
  ['niejednoznaczny kod', `?code=test-code&code=drugi&state=${state}`],
])('odrzuca nieprawidłowy powrót z Google (%s)', async (_label, search) => {
  const post = await prepareCallback(search)
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Rozpocznij logowanie ponownie.')
  expect(location.pathname).toBe('/logowanie')
  expect(location.search).toBe('')
  expect(post).not.toHaveBeenCalled()
  expect(sessionStorage.length).toBe(0)
})

test('anulowanie wraca do logowania z czytelnym komunikatem', async () => {
  const post = await prepareCallback(`?error=access_denied&state=${state}`)
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Logowanie przez Google zostało anulowane.')
  expect(post).not.toHaveBeenCalled()
})

test('obsługuje odpowiedź API dla odrzuconego konta Google', async () => {
  const post = await prepareCallback(`?code=test-code&state=${state}`,
    Response.json({ detail: 'Google nie potwierdził adresu e-mail tego konta.' }, { status: 403 }))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Google nie potwierdził adresu e-mail tego konta.')
  expect(post).toHaveBeenCalledTimes(1)
})

test('pozostawia logowanie e-mailem dostępne, gdy rozpoczęcie logowania Google się nie uda', async () => {
  history.replaceState(null, '', '/logowanie')
  vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve(
    new Response(null, { status: url === endpoint ? 503 : 401 }),
  )))
  render(<App />)
  const button = screen.getByRole('button', { name: 'Kontynuuj z Google' })
  expect(button).toHaveAccessibleDescription(/regulamin i politykę prywatności/)
  await waitFor(() => expect(button).toBeEnabled())
  fireEvent.click(button)
  expect(await screen.findByRole('alert')).toHaveTextContent('Logowanie przez Google jest teraz niedostępne.')
  expect(screen.getByRole('button', { name: 'Zaloguj się' })).toBeEnabled()
})

test('odrzuca adres przekierowania spoza Google', async () => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(
    Response.json({ authorization_url: `https://example.org/o/oauth2/v2/auth?state=${state}`, state }),
  )))
  await expect(prepareGoogleSignIn()).rejects.toThrow('Logowanie przez Google jest teraz niedostępne.')
  expect(sessionStorage.length).toBe(0)
})
