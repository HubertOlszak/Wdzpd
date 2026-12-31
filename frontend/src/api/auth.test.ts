import { afterEach, expect, test, vi } from 'vitest'

import { fetchAccount } from './auth'

const userPath = '/api/v1/auth/user/'
const refreshPath = '/api/v1/auth/token/refresh/'
const account = { email: 'wolontariusz@example.org', is_staff: false }
const anonymous = () => new Response(null, { status: 401 })
const signal = () => new AbortController().signal

afterEach(() => vi.unstubAllGlobals())

test('sesja z ważnym ciasteczkiem nie wymaga odświeżenia', async () => {
  const request = vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json(account))
  vi.stubGlobal('fetch', request)
  await expect(fetchAccount(signal())).resolves.toEqual(account)
  expect(request.mock.calls.map(([url]) => url)).toEqual([userPath])
})

test('po 401 odświeża sesję ciasteczkami i ponawia odczyt konta raz', async () => {
  const request = vi.fn<typeof fetch>()
    .mockResolvedValueOnce(anonymous())
    .mockResolvedValueOnce(Response.json({}))
    .mockResolvedValueOnce(Response.json(account))
  vi.stubGlobal('fetch', request)
  await expect(fetchAccount(signal())).resolves.toEqual(account)
  expect(request.mock.calls.map(([url]) => url)).toEqual([userPath, refreshPath, userPath])
  expect(request.mock.calls[1][1]).toEqual({
    method: 'POST', credentials: 'include', headers: { Accept: 'application/json' },
  })
})

test('401 z odświeżenia kończy próbę bez ponawiania pętli', async () => {
  const request = vi.fn<typeof fetch>().mockImplementation(async () => anonymous())
  vi.stubGlobal('fetch', request)
  await expect(fetchAccount(signal())).resolves.toBeNull()
  expect(request.mock.calls.map(([url]) => url)).toEqual([userPath, refreshPath])
})

test('błąd serwera podczas odświeżenia pozwala ponowić próbę później', async () => {
  const request = vi.fn<typeof fetch>()
    .mockResolvedValueOnce(anonymous())
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(anonymous())
    .mockResolvedValueOnce(Response.json({}))
    .mockResolvedValueOnce(Response.json(account))
  vi.stubGlobal('fetch', request)
  await expect(fetchAccount(signal())).rejects.toThrow('Nie udało się odświeżyć sesji.')
  await expect(fetchAccount(signal())).resolves.toEqual(account)
})

test('równoległe odczyty czekają na jedno odświeżenie', async () => {
  let refreshed = false
  const request = vi.fn<typeof fetch>(async url => {
    if (url === userPath) return refreshed ? Response.json(account) : anonymous()
    expect(url).toBe(refreshPath)
    await Promise.resolve()
    refreshed = true
    return Response.json({})
  })
  vi.stubGlobal('fetch', request)
  await expect(Promise.all([fetchAccount(signal()), fetchAccount(signal())])).resolves.toEqual([account, account])
  expect(request.mock.calls.filter(([url]) => url === refreshPath)).toHaveLength(1)
})

test('po uzyskaniu blokady korzysta z ciasteczek odnowionych przez inną kartę', async () => {
  const lock = vi.fn(async (_name: string, operation: () => Promise<unknown>) => operation())
  vi.stubGlobal('navigator', { locks: { request: lock } })
  const request = vi.fn<typeof fetch>()
    .mockResolvedValueOnce(anonymous())
    .mockResolvedValueOnce(Response.json(account))
  vi.stubGlobal('fetch', request)
  await expect(fetchAccount(signal())).resolves.toEqual(account)
  expect(lock).toHaveBeenCalledWith('wdzpd-session-refresh', expect.any(Function))
  expect(request.mock.calls.map(([url]) => url)).toEqual([userPath, userPath])
})
