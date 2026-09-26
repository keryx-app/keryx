import { createFileRoute } from '@tanstack/react-router'

import { VerifyStatus } from '@/features/user/components/VerifyStatus'

export const Route = createFileRoute('/auth/verify')({
  validateSearch: (search: Record<string, unknown>) => ({
    token: typeof search.token === 'string' ? search.token : '',
  }),
  component: VerifyPage,
})

function VerifyPage() {
  return (
    <div className="flex flex-1 items-center justify-center bg-background p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-card p-6 shadow-sm">
        <h1 className="mb-6 text-center text-2xl font-bold text-foreground">
          Email verification
        </h1>
        <VerifyStatus />
      </div>
    </div>
  )
}
