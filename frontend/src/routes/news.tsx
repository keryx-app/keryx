import {
  Link,
  createFileRoute,
  useNavigate,
  useSearch,
} from '@tanstack/react-router'
import { Tags } from 'lucide-react'

import type { Period } from '@/api/openapi'
import { Button } from '@/components/ui/button'
import { useBriefingEvents } from '@/features/briefing/api/useBriefingEvents'
import { BriefingPage } from '@/features/briefing/components/BriefingPage'
import { useBriefingTab } from '@/features/briefing/hooks/useBriefingTab'
import { RequireAuth } from '@/features/user/components/RequireAuth'
import { HidePaywalledToggle } from '@/features/news/components/HidePaywalledToggle'
import { NewsTabs } from '@/features/news/components/NewsTabs'
import { useMarkSeen } from '@/features/top-stories/api/queries/useMarkSeen'
import { TopStoriesPanel } from '@/features/top-stories/components/TopStoriesPanel'

const PERIODS: readonly Period[] = ['day', 'week', 'month']
const DEFAULT_PERIOD: Period = 'day'

const isPeriod = (value: unknown): value is Period =>
  typeof value === 'string' && (PERIODS as readonly string[]).includes(value)

export const Route = createFileRoute('/news')({
  validateSearch: (
    search: Record<string, unknown>,
  ): {
    tag?: string
    hidePaywalled?: boolean
    tab?: string
    period?: Period
    personalized?: false
  } => ({
    tag: typeof search.tag === 'string' ? search.tag : undefined,
    hidePaywalled:
      typeof search.hidePaywalled === 'boolean'
        ? search.hidePaywalled
        : undefined,
    // Which tab is open (useNewsTabs). Any string passes here; NewsTabs
    // falls back to its default for a value it doesn't know.
    tab: typeof search.tab === 'string' ? search.tab : undefined,
    // Top stories' period. Missing or unknown means Past 24h, which is left
    // out of the URL.
    period: isPeriod(search.period) ? search.period : undefined,
    // Top stories' Personalized switch. On is the default and is left out
    // of the URL, so only `false` is kept.
    personalized: search.personalized === false ? false : undefined,
  }),
  component: NewsPage,
})

function NewsPage() {
  return (
    <RequireAuth>
      <NewsContent />
    </RequireAuth>
  )
}

// Split out so the briefing query and its event stream only run for
// signed-in readers.
function NewsContent() {
  useBriefingEvents()
  const { badge, showNextBriefing } = useBriefingTab()
  // Stamped once per page load, on any tab, so Top stories' markers compare
  // against the visit before this one.
  const { previousSeenAt } = useMarkSeen()
  const { period = DEFAULT_PERIOD, personalized = true } = useSearch({
    from: '/news',
  })
  const navigate = useNavigate({ from: '/news' })
  const selectPeriod = (next: Period) =>
    navigate({
      search: (prev) => ({
        ...prev,
        period: next === DEFAULT_PERIOD ? undefined : next,
      }),
      replace: true,
    })
  const selectPersonalized = (next: boolean) =>
    navigate({
      search: (prev) => ({ ...prev, personalized: next ? undefined : false }),
      replace: true,
    })
  return (
    <div className="p-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">News</h1>
        <div className="flex items-center gap-2">
          <HidePaywalledToggle />
          <Button
            variant="outline"
            nativeButton={false}
            render={
              <Link to="/settings/preferences" search={{ tab: 'topics' }} />
            }
          >
            <Tags />
            Topics
          </Button>
        </div>
      </div>
      <NewsTabs
        briefingPanel={<BriefingPage />}
        briefingBadge={badge}
        onBriefingTabClick={showNextBriefing}
        topStoriesPanel={
          <TopStoriesPanel
            period={period}
            onPeriodChange={selectPeriod}
            personalized={personalized}
            onPersonalizedChange={selectPersonalized}
            previousSeenAt={previousSeenAt}
          />
        }
      />
    </div>
  )
}
