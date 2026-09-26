import { useResendVerificationEmail } from './useResendVerificationEmail'

export const VerifyEmailNotice = () => {
  const { email, resend, isSending, error, isSuccess } =
    useResendVerificationEmail()

  return (
    <div className="flex flex-col items-center gap-4 text-center">
      <h1 className="text-2xl font-bold text-foreground">Verify your email</h1>
      <p className="text-sm text-muted-foreground">
        We sent a verification link to {email}. Click it to activate your
        account before continuing.
      </p>
      {isSuccess && (
        <p className="text-sm text-green-600 dark:text-green-400">
          Verification email sent.
        </p>
      )}
      {error && <p className="text-sm text-destructive">{error}</p>}
      <button
        type="button"
        onClick={() => void resend()}
        disabled={isSending}
        className="rounded-md bg-primary px-3 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/80 disabled:opacity-50"
      >
        {isSending ? 'Sending…' : 'Resend verification email'}
      </button>
    </div>
  )
}
