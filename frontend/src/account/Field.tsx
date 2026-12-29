export function Field({ name, label, error, hint }: {
  name: 'email' | 'password' | 'password1' | 'password2' | 'new_password1' | 'new_password2'
  label: string
  error?: string
  hint?: string
}) {
  const email = name === 'email'
  return (
    <div>
      <label htmlFor={name}>{label}</label>
      <input id={name} name={name} required type={email ? 'email' : 'password'}
        autoComplete={email ? 'email' : name === 'password' ? 'current-password' : 'new-password'}
        aria-invalid={!!error} aria-describedby={hint || error ? name + '-help' : undefined} />
      <div id={name + '-help'}>
        {hint && <small>{hint}</small>}
        {error && <small role="alert">{error}</small>}
      </div>
    </div>
  )
}
