import { useVerify } from './useVerify'

export const VerifyStatus = () => {
  const { error, isSuccess } = useVerify()

  if (isSuccess) {
    return (
      <p className="text-center text-sm text-green-600 dark:text-green-400">
        Your email has been verified. Redirecting…
      </p>
    )
  }

  if (error) {
    return <p className="text-center text-sm text-destructive">{error}</p>
  }

  return (
    <p className="text-center text-sm text-muted-foreground">
      Verifying your email…
    </p>
  )
}
