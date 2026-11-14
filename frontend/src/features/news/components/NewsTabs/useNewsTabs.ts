import { useNavigate, useSearch } from '@tanstack/react-router'

const NEWS_TABS = ['briefing', 'recent', 'bookmarked', 'summary'] as const

export type NewsTab = (typeof NEWS_TABS)[number]

type UseNewsTabsArgs = {
  hasBriefing: boolean
}

const isNewsTab = (value: string): value is NewsTab =>
  (NEWS_TABS as readonly string[]).includes(value)

/**
 * The active News tab lives in the URL (`?tab=`), so a link or button
 * elsewhere (e.g. the Briefing's "Open All news") can switch it, and a
 * reload keeps it. The default tab is left out of the URL.
 */
export const useNewsTabs = ({ hasBriefing }: UseNewsTabsArgs) => {
  const { tab } = useSearch({ from: '/news' })
  const navigate = useNavigate({ from: '/news' })
  const defaultTab: NewsTab = hasBriefing ? 'briefing' : 'recent'

  const isAvailable = (value: string | undefined): value is NewsTab =>
    value !== undefined &&
    isNewsTab(value) &&
    (value !== 'briefing' || hasBriefing)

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
