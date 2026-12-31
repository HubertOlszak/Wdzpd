import { render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { App } from './App'

afterEach(() => vi.unstubAllGlobals())

function stubFetch(result: Response | Error) {
  const fetchMock = vi.fn<typeof fetch>(input => {
    if (input !== '/health') return Promise.resolve(new Response(null, { status: 401 }))
    return result instanceof Error ? Promise.reject(result) : Promise.resolve(result)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

test('pokazuje, że backend działa', async () => {
  const fetchMock = stubFetch(Response.json({ status: 'ok' }))

  render(<App />)

  expect(screen.getByRole('status')).toHaveTextContent('Sprawdzam backend…')
  expect(await screen.findByText('Backend działa i ma połączenie z bazą.')).toBeVisible()
  expect(fetchMock).toHaveBeenCalledWith('/health', expect.objectContaining({ signal: expect.any(AbortSignal) }))
})

test.each([
  {
    name: 'brak bazy',
    result: () => Response.json({ status: 'error' }, { status: 503 }),
    text: 'Backend działa, ale nie ma połączenia z bazą.',
  },
  {
    name: 'brak sieci',
    result: () => new TypeError('Failed to fetch'),
    text: 'Backend nie odpowiada.',
  },
  {
    name: 'błąd proxy',
    result: () => new Response('Bad Gateway', { status: 502 }),
    text: 'Backend nie odpowiada.',
  },
  {
    // Bez działającego proxy serwer oddaje index.html z kodem 200.
    name: 'strona HTML zamiast API',
    result: () => new Response('<!doctype html>'),
    text: 'Backend nie odpowiada.',
  },
])('rozpoznaje problem: $name', async ({ result, text }) => {
  stubFetch(result())

  render(<App />)

  expect(await screen.findByText(text)).toBeVisible()
})
