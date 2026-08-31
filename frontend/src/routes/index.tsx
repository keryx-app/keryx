import { Link, createFileRoute } from '@tanstack/react-router'

import { Button } from '@/components/ui/button'
import { RedirectAuthenticated } from '@/features/user/components/RedirectAuthenticated'

export const Route = createFileRoute('/')({ component: Home })

function Home() {
  return (
    <RedirectAuthenticated to="/news">
      <div className="flex flex-1 flex-col items-center justify-center gap-6 px-4 text-center">
        <h1 className="max-w-2xl text-4xl font-bold text-foreground">
          The news that matters to you, all in one feed.
        </h1>
        <p className="max-w-xl text-lg text-muted-foreground">
          Keryx gathers the latest headlines from the sources you trust into one
          clean, personalized reading list.
        </p>
        <Button nativeButton={false} render={<Link to="/auth/signup" />}>
          Register Now
        </Button>
      </div>
    </RedirectAuthenticated>
  )
}
