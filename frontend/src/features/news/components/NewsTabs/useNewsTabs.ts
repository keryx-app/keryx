import { useNavigate, useSearch } from '@tanstack/react-router'

const NEWS_TABS = ['briefing', 'top', 'recent', 'bookmarked'] as const

export type NewsTab = (typeof NEWS_TABS)[number]

type UseNewsTabsArgs = {
  hasBriefing: boolean
  hasTopStories?: boolean
}

const isNewsTab = (value: string): value is NewsTab =>
  (NEWS_TABS as readonly string[]).includes(value)

/**
 * The active News tab lives in the URL (`?tab=`), so a link or button
 * elsewhere (e.g. the Briefing's "Open All news") can switch it, and a
 * reload keeps it. The default tab is left out of the URL.
 */
export const useNewsTabs = ({
  hasBriefing,
  hasTopStories = false,
}: UseNewsTabsArgs) => {
  const { tab } = useSearch({ from: '/news' })
  const navigate = useNavigate({ from: '/news' })
  const defaultTab: NewsTab = hasBriefing ? 'briefing' : 'recent'

  const isAvailable = (value: string | undefined): value is NewsTab =>
    value !== undefined &&
    isNewsTab(value) &&
    (value !== 'briefing' || hasBriefing) &&
    (value !== 'top' || hasTopStories)

  const selectTab = (next: string) => {
    navigate({
      search: (prev) => ({
        ...prev,
        tab: next === defaultTab ? undefined : next,
      }),
      replace: true,
    })
  }

  return {
    activeTab: isAvailable(tab) ? tab : defaultTab,
    selectTab,
  }
}
