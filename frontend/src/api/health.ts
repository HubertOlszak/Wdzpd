import { apiUrl } from './client'

export type Health = 'ok' | 'database-error'

/** Rzuca wyjątek, gdy backend nie odpowiada albo odpowiada ktoś inny niż backend. */
export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch(apiUrl('/health'), { signal })
  const body: { status?: string } = await response.json()

  if (response.ok && body.status === 'ok') return 'ok'
  if (response.status === 503 && body.status === 'error') return 'database-error'
  throw new Error(`Nieoczekiwana odpowiedź /health: ${response.status}`)
}
