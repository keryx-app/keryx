import { Link } from '@tanstack/react-router'

import { Button } from '@/components/ui/button'

export type BriefingEmptyProps = {
  since: string | null
}

export const BriefingEmpty = ({ since }: BriefingEmptyProps) => (
  <section className="flex flex-col items-center gap-3 py-16 text-center">
    <h2 className="text-xl font-semibold">
      {since ? `Nothing new since ${since}` : 'Nothing new yet'}
    </h2>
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
