// Pusty VITE_API_URL oznacza ten sam adres, z którego działa frontend (proxy w Vite albo nginx).
// Pełny adres podajemy wtedy, gdy API ma osobną domenę. Vite wpisuje go podczas budowania.
const baseUrl = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')

export function apiUrl(path: string): string {
  return `${baseUrl}${path}`
}
