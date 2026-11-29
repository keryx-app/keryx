import { createFileRoute } from '@tanstack/react-router'

import { UnsubscribeResult } from '@/features/newsletter/components/UnsubscribeResult'

// Public: the link in a newsletter email lands here, logged in or not.
export const Route = createFileRoute('/newsletter/unsubscribe')({
  validateSearch: (search: Record<string, unknown>): { token: string } => ({
    token: typeof search.token === 'string' ? search.token : '',
  }),
  component: UnsubscribeRoute,
})

function UnsubscribeRoute() {
  const { token } = Route.useSearch()
  return (
    <div className="flex flex-1 items-center justify-center bg-background p-4">
      <div className="w-full max-w-md rounded-lg border border-border bg-card p-6 shadow-sm">
        <UnsubscribeResult token={token} />
      </div>
    </div>
  )
}
