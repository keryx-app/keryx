import { useSignupForm } from './useSignupForm'

export const SignupForm = () => {
  const {
    email,
    setEmail,
    password,
    setPassword,
    error,
    isSubmitting,
    isSuccess,
    handleSubmit,
  } = useSignupForm()

  if (isSuccess) {
    return (
      <p className="text-center text-sm text-green-700">
        Account created. You can now log in.
      </p>
    )
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <label htmlFor="email" className="text-sm font-medium text-gray-700">
          Email
        </label>
        <input
          id="email"
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className="rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-500 focus:outline-none"
        />
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor="password" className="text-sm font-medium text-gray-700">
          Password
        </label>
        <input
          id="password"
          type="password"
          required
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className="rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-500 focus:outline-none"
        />
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <button
        type="submit"
        disabled={isSubmitting}
        className="rounded-md bg-gray-900 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
      >
        {isSubmitting ? 'Creating account…' : 'Sign up'}
      </button>
    </form>
  )
}
