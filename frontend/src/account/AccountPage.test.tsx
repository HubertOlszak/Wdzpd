import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { App } from '../App'

function openPage(path: string, response: Response) {
  history.replaceState(null, '', path)
  const request = vi.fn<typeof fetch>().mockResolvedValueOnce(response)
  vi.stubGlobal('fetch', request)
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

function submit() {
  fireEvent.click(screen.getByRole('button'))
}

const email = 'zofia@example.org'
const password = 'Testowe-hasło-123'

test('rejestracja wymaga zgody, prawidłowego adresu i zgodnych haseł', async () => {
  const request = openPage('/rejestracja', Response.json({ detail: 'OK' }, { status: 201 }))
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
  expect(screen.getByRole('button')).toBeDisabled()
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
  fill('Adres e-mail', email)
  fill('Hasło', password)
  submit()
  expect(await screen.findByText('Logowanie powiodło się')).toBeVisible()
  expect(request).toHaveBeenCalledWith('/api/v1/auth/login/', expect.objectContaining({
    method: 'POST', credentials: 'include', body: JSON.stringify({ email, password }),
  }))
  submit()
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
  fill('Adres e-mail', email)
  fill('Hasło', password)
  submit()
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(screen.getByRole('button')).toBeEnabled()
  if ('email' in data) expect(screen.getByLabelText('Adres e-mail')).toHaveAccessibleDescription(message)
})

test('przejście z logowania do rejestracji czyści hasło', () => {
  openPage('/logowanie', Response.json({}))
  fill('Hasło', password)
  fireEvent.click(screen.getAllByRole('link', { name: 'Załóż konto' })[0])
  expect(location.pathname).toBe('/rejestracja')
  expect(screen.getByLabelText('Hasło')).toHaveValue('')
})
