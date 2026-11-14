import { Skeleton } from '@/components/ui/skeleton'

import { BriefingEmpty } from '../BriefingEmpty'
import { BriefingHeader } from '../BriefingHeader'
import { BriefingItem } from '../BriefingItem'
import { BriefingTier } from '../BriefingTier'
import { CaughtUp } from '../CaughtUp'
import { useBriefingPage } from './useBriefingPage'

export const BriefingPage = () => {
  const page = useBriefingPage()

  if (page.status === 'loading') {
    return (
      <div aria-label="Loading your briefing" className="space-y-4 pt-6">
        <Skeleton className="h-9 w-72" />
        <Skeleton className="h-5 w-56" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    )
  }

  if (page.status === 'error') {
    return (
      <p className="py-16 text-center text-sm text-muted-foreground">
        We couldn’t load your briefing. Try again later.
      </p>
    )
  }

  if (page.status === 'empty') {
    return <BriefingEmpty since={page.since} />
  }

  return (
    <div className="mx-auto max-w-3xl pt-6">
      {page.since && (
        <BriefingHeader
          since={page.since}
          storyCount={page.storyCount}
          newCount={page.newCount}
          jumpLinks={page.tiers.map((tier) => ({
            id: tier.id,
            label: tier.label,
            count: tier.items.length,
          }))}
          canExpand={page.canExpand}
          allExpanded={page.allExpanded}
          onToggleAll={page.toggleAll}
        />
      )}
      {page.tiers.map((tier) => (
        <BriefingTier
          key={tier.id}
          id={tier.id}
          label={tier.label}
          description={tier.description}
        >
          {tier.items.map(({ item, number }) => (
            <BriefingItem
              key={item.candidate_id}
              item={item}
              number={number}
              isOpen={page.isOpen(item.candidate_id)}
              onToggle={() => page.toggleItem(item.candidate_id)}
            />
          ))}
        </BriefingTier>
      ))}
      {page.sinceWeekday && (
        <CaughtUp
          since={page.sinceWeekday}
          remainingCount={page.remainingCount}
        />
      )}
    </div>
  )
}
