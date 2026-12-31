import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { App } from '../App'

const email = 'zofia@example.org'
const newPassword = 'Testowe-nowe-hasło!'
const resetPath = '/nowe-haslo/test-uid/test-token'

function openPage(path: string) {
  history.replaceState(null, '', path)
  const post = vi.fn<typeof fetch>()
  const session = vi.fn(() => Promise.resolve(new Response(null, { status: 401 })))
  vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) => {
    if (input === '/api/v1/auth/user/') return session()
    if (input === '/api/v1/auth/token/refresh/') return Promise.resolve(new Response(null, { status: 401 }))
    return post(input, init)
  })
  render(<App />)
  return { post, session }
}

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label, { exact: true }), { target: { value } })
}

function setPasswords(password: string, confirmation = password) {
  fill('Nowe hasło', password)
  fill('Powtórz nowe hasło', confirmation)
}

function submit(label: string) {
  fireEvent.click(screen.getByRole('button', { name: label }))
}

afterEach(() => {
  vi.unstubAllGlobals()
  history.replaceState(null, '', '/')
})

test('prośba o link waliduje adres i wyświetla neutralny komunikat', async () => {
  const { post } = openPage('/logowanie')
  fireEvent.click(screen.getByRole('link', { name: 'Nie pamiętasz hasła?' }))
  fill('Adres e-mail', 'zly-adres')
  submit('Wyślij link')
  expect(screen.getByRole('alert')).toHaveTextContent('Podaj poprawny adres e-mail.')
  expect(post).not.toHaveBeenCalled()

  let finish!: (response: Response) => void
  post.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  fill('Adres e-mail', email)
  submit('Wyślij link')
  const busyButton = screen.getByRole('button', { name: 'Wysyłanie…' })
  expect(busyButton).toBeDisabled()
  fireEvent.click(busyButton)
  expect(post).toHaveBeenCalledTimes(1)
  expect(post).toHaveBeenCalledWith('/api/v1/auth/password/reset/', expect.objectContaining({
    method: 'POST', body: JSON.stringify({ email }),
  }))
  finish(Response.json({ detail: 'OK' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Jeśli konto z tym adresem istnieje')
})

test('waliduje nowe hasło, obsługuje błąd pola z API i pozwala zapisać z tego samego linku', async () => {
  const { post, session } = openPage(resetPath)
  setPasswords('krótkie', 'inne')
  submit('Zapisz nowe hasło')
  expect(screen.getByLabelText('Nowe hasło', { exact: true })).toHaveAccessibleDescription(/co najmniej 10 znaków/)
  expect(screen.getByLabelText('Powtórz nowe hasło')).toHaveAccessibleDescription(/to samo hasło/)
  expect(post).not.toHaveBeenCalled()

  post.mockResolvedValueOnce(Response.json(
    { new_password2: ['Hasło nie może składać się wyłącznie z cyfr.'] }, { status: 400 },
  ))
  setPasswords('12345678901234')
  submit('Zapisz nowe hasło')
  expect(await screen.findByRole('alert')).toHaveTextContent(/wyłącznie z cyfr/)

  post.mockResolvedValueOnce(Response.json({ detail: 'OK' }))
  setPasswords(newPassword)
  submit('Zapisz nowe hasło')
  expect(await screen.findByRole('heading', { name: 'Hasło zostało zmienione' })).toBeVisible()
  expect(location.pathname).toBe('/reset-hasla/gotowe')
  expect(screen.getByRole('link', { name: 'Przejdź do logowania' })).toHaveAttribute('href', '/logowanie')
  expect(post).toHaveBeenLastCalledWith('/api/v1/auth/password/reset/confirm/', expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({ uid: 'test-uid', token: 'test-token', new_password1: newPassword, new_password2: newPassword }),
  }))
  await waitFor(() => expect(session).toHaveBeenCalledTimes(2))
})

test.each(['token', 'uid'])('błąd parametru %s pozwala poprosić o nowy link', async field => {
  const { post } = openPage(resetPath)
  post.mockResolvedValueOnce(Response.json({ [field]: ['Nieprawidłowa wartość.'] }, { status: 400 }))
  setPasswords(newPassword)
  submit('Zapisz nowe hasło')
  expect(await screen.findByRole('alert')).toHaveTextContent('Link jest nieprawidłowy lub wygasł.')
  expect(screen.queryByRole('button', { name: 'Zapisz nowe hasło' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Poproś o nowy link' }))
  expect(screen.getByRole('heading', { name: 'Zresetuj hasło' })).toBeVisible()
})

test('niepełny link pokazuje drogę do wysłania nowej prośby', async () => {
  const { post } = openPage('/nowe-haslo/test-uid')
  expect(await screen.findByRole('alert')).toHaveTextContent('Link jest nieprawidłowy lub wygasł.')
  expect(post).not.toHaveBeenCalled()
})

test.each([429, 503])('prośbę można ponowić po błędzie %s', async status => {
  const { post } = openPage('/reset-hasla')
  post.mockResolvedValueOnce(Response.json({}, { status }))
  fill('Adres e-mail', email)
  submit('Wyślij link')
  expect(await screen.findByRole('alert')).toHaveTextContent(/spróbuj ponownie/i)
  expect(screen.getByRole('button', { name: 'Wyślij link' })).toBeEnabled()
})
