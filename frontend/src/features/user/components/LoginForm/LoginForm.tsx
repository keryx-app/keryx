import { useLoginForm, validateEmail, validatePassword } from './useLoginForm'

export const LoginForm = () => {
  const { form, error, isSuccess } = useLoginForm()

  if (isSuccess) {
    return (
      <p className="text-center text-sm text-green-700">
        Logged in successfully.
      </p>
    )
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        event.stopPropagation()
        void form.handleSubmit()
      }}
      className="flex flex-col gap-4"
    >
      <form.Field name="email" validators={{ onChange: validateEmail }}>
        {(field) => (
          <div className="flex flex-col gap-1">
            <label
              htmlFor={field.name}
              className="text-sm font-medium text-gray-700"
            >
              Email
            </label>
            <input
              id={field.name}
              name={field.name}
              type="email"
              autoComplete="email"
              value={field.state.value}
              onBlur={field.handleBlur}
              onChange={(event) => field.handleChange(event.target.value)}
              className="rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-500 focus:outline-none"
            />
            {field.state.meta.isTouched && field.state.meta.errors[0] && (
              <p className="text-sm text-red-600">
                {field.state.meta.errors[0]}
              </p>
            )}
          </div>
        )}
      </form.Field>

      <form.Field name="password" validators={{ onChange: validatePassword }}>
        {(field) => (
          <div className="flex flex-col gap-1">
            <label
              htmlFor={field.name}
              className="text-sm font-medium text-gray-700"
            >
              Password
            </label>
            <input
              id={field.name}
              name={field.name}
              type="password"
              autoComplete="current-password"
              value={field.state.value}
              onBlur={field.handleBlur}
              onChange={(event) => field.handleChange(event.target.value)}
              className="rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-500 focus:outline-none"
            />
            {field.state.meta.isTouched && field.state.meta.errors[0] && (
              <p className="text-sm text-red-600">
                {field.state.meta.errors[0]}
              </p>
            )}
          </div>
        )}
      </form.Field>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <form.Subscribe
        selector={(state) => [state.canSubmit, state.isSubmitting] as const}
      >
        {([canSubmit, isSubmitting]) => (
          <button
            type="submit"
            disabled={!canSubmit}
            className="rounded-md bg-gray-900 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
          >
            {isSubmitting ? 'Logging in…' : 'Log in'}
          </button>
        )}
      </form.Subscribe>
    </form>
  )
}
