import { useEffect, useState } from 'react'

import { fetchHealth, type Health } from './api/health'

type BackendState = Health | 'checking' | 'unreachable'

const messages: Record<BackendState, string> = {
  checking: 'Sprawdzam backend…',
  ok: 'Backend działa i ma połączenie z bazą.',
  'database-error': 'Backend działa, ale nie ma połączenia z bazą.',
  unreachable: 'Backend nie odpowiada.',
}

export function App() {
  const [backend, setBackend] = useState<BackendState>('checking')

  useEffect(() => {
    const controller = new AbortController()

    fetchHealth(controller.signal)
      .then(setBackend)
      .catch(() => {
        if (!controller.signal.aborted) setBackend('unreachable')
      })

    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>System do zarządzania wolontariatem i akcjami społecznymi</h1>
      <p role="status">{messages[backend]}</p>
    </main>
  )
}
