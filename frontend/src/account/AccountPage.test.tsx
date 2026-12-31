import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { App } from '../App'

function openPage(path: string, response: Response, account?: { email: string; is_staff: boolean }) {
  history.replaceState(null, '', path)
  const request = vi.fn<typeof fetch>().mockResolvedValueOnce(response)
  vi.stubGlobal('fetch', vi.fn<typeof fetch>((...args) => {
    if (args[0] === '/api/v1/auth/user/') {
      return Promise.resolve(account ? Response.json(account) : new Response(null, { status: 401 }))
    }
    if (args[0] === '/api/v1/auth/token/refresh/') return Promise.resolve(new Response(null, { status: 401 }))
    return request(...args)
  }))
  render(<App />)
  return request
}

afterEach(() => {
  vi.unstubAllGlobals()
  history.replaceState(null, '', '/')
})

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

function accountAction() {
  return screen.getByRole('button', { name: /^(Zaloguj się|Załóż konto|Aktywuj konto|Wyślij link|Wysyłanie…)$/ })
}

function submit() {
  fireEvent.click(accountAction())
}

const email = 'zofia@example.org'
const password = 'Testowe-hasło-123'

test('rejestracja wymaga zgody, prawidłowego adresu i zgodnych haseł', async () => {
  const request = openPage('/rejestracja', Response.json({ detail: 'OK' }, { status: 201 }))
  await waitFor(() => expect(accountAction()).toBeEnabled())
  fill('Adres e-mail', 'zofia')
  fill('Hasło', 'test')
  submit()
  expect(screen.getAllByRole('alert')).toHaveLength(4)
  expect(request).not.toHaveBeenCalled()

  fill('Adres e-mail', email)
  fill('Hasło', password)
  fill('Powtórz hasło', password)
  fireEvent.click(screen.getByRole('checkbox'))
  submit()
  expect(accountAction()).toBeDisabled()
  expect(await screen.findByText('Sprawdź skrzynkę')).toBeVisible()
  expect(request).toHaveBeenCalledWith('/api/v1/auth/registration/', expect.objectContaining({
    method: 'POST', credentials: 'include',
    body: JSON.stringify({ email, password1: password, password2: password, terms_accepted: true }),
  }))
})

test('aktywacja przekazuje klucz raz i usuwa go z adresu', async () => {
  const request = openPage('/aktywacja/test-key', Response.json({ detail: 'OK' }))
  submit()
  expect(await screen.findByText(/Konto jest aktywne/)).toBeVisible()
  expect(location.pathname).toBe('/logowanie')
  expect(request).toHaveBeenCalledTimes(1)
  expect(request).toHaveBeenCalledWith('/api/v1/auth/registration/verify-email/',
    expect.objectContaining({ body: JSON.stringify({ key: 'test-key' }) }))
})

test('logowanie i wylogowanie korzystają z sesji serwera', async () => {
  const request = openPage('/logowanie', Response.json({ user: { email } }))
  request.mockResolvedValueOnce(Response.json({ detail: 'OK' }))
  await waitFor(() => expect(accountAction()).toBeEnabled())
  fill('Adres e-mail', email)
  fill('Hasło', password)
  submit()
  expect(await screen.findByRole('heading', { name: 'Moje konto' })).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Zaloguj się' })).not.toBeInTheDocument()
  expect(request).toHaveBeenCalledWith('/api/v1/auth/login/', expect.objectContaining({
    method: 'POST', credentials: 'include', body: JSON.stringify({ email, password }),
  }))
  fireEvent.click(screen.getByRole('button', { name: 'Wyloguj się' }))
  expect(await screen.findByLabelText('Hasło')).toHaveValue('')
  expect(request.mock.calls[1][0]).toBe('/api/v1/auth/logout/')
})

test.each([
  [400, { email: ['Błędny adres.'] }, 'Błędny adres.'],
  [400, { non_field_errors: ['Sprawdź dane.'] }, 'Sprawdź dane.'],
  [429, {}, 'Zbyt wiele prób'],
  [502, {}, 'Nie udało się połączyć'],
])('pokazuje błędy API przy logowaniu (%i)', async (status, data, message) => {
  openPage('/logowanie', Response.json(data, { status }))
  await waitFor(() => expect(accountAction()).toBeEnabled())
  fill('Adres e-mail', email)
  fill('Hasło', password)
  submit()
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(accountAction()).toBeEnabled()
  if ('email' in data) expect(screen.getByLabelText('Adres e-mail')).toHaveAccessibleDescription(message)
})

test('przejście z logowania do rejestracji czyści hasło', async () => {
  openPage('/logowanie', Response.json({}))
  await waitFor(() => expect(accountAction()).toBeEnabled())
  expect(document.title).toBe('Zaloguj się · Wdzpd')
  fill('Hasło', password)
  fireEvent.click(screen.getAllByRole('link', { name: 'Załóż konto' })[0])
  expect(location.pathname).toBe('/rejestracja')
  expect(document.title).toBe('Załóż konto · Wdzpd')
  expect(screen.getByLabelText('Hasło')).toHaveValue('')
})

test('po ponownym otwarciu strony odczytuje sesję z API', async () => {
  const request = openPage('/konto', new Response(null, { status: 401 }), { email, is_staff: false })
  expect(await screen.findByText(`Zalogowano jako ${email}.`)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Wyloguj się' }))
  expect(await screen.findByRole('heading', { name: 'Zaloguj się' })).toBeVisible()
  expect(request.mock.calls[0][0]).toBe('/api/v1/auth/logout/')
})

test('po odrzuceniu linku pozwala wysłać nowy link aktywacyjny', async () => {
  const request = openPage('/aktywacja/stary-klucz', new Response(null, { status: 404 }))
  request.mockResolvedValueOnce(Response.json({ detail: 'OK' }))
  submit()
  expect(await screen.findByRole('alert')).toHaveTextContent('Link aktywacyjny jest nieprawidłowy lub wygasł')
  fireEvent.click(screen.getByRole('link', { name: 'Wyślij nowy link' }))
  fill('Adres e-mail', email)
  submit()
  expect(await screen.findByRole('status')).toHaveTextContent('Jeśli pod tym adresem jest konto')
  expect(request.mock.calls[1][0]).toBe('/api/v1/auth/registration/resend-email/')
  expect(request.mock.calls[1][1]?.body).toBe(JSON.stringify({ email }))
})
