import { Link } from '@tanstack/react-router'

import { Button } from '@/components/ui/button'

export type CaughtUpProps = {
  since: string
  remainingCount: number
}

const otherStories = (count: number) =>
  count === 1
    ? ' 1 other story is in All news.'
    : ` ${count} other stories are in All news.`

export const CaughtUp = ({ since, remainingCount }: CaughtUpProps) => (
  <section className="mt-12 flex flex-col items-center gap-3 py-10 text-center">
    <h3 className="text-xl font-semibold">You’re caught up</h3>
    <p className="text-sm text-muted-foreground">
      {`That’s everything important since ${since}.`}
      {remainingCount > 0 && otherStories(remainingCount)}
    </p>
    <Button
      variant="outline"
      nativeButton={false}
      render={
        <Link to="/news" search={(prev) => ({ ...prev, tab: 'recent' })} />
      }
    >
      Open All news
    </Button>
  </section>
)
