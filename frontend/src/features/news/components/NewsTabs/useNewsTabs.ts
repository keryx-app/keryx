import { useNavigate, useSearch } from '@tanstack/react-router'

const NEWS_TABS = ['top', 'recent', 'bookmarked'] as const

export type NewsTab = (typeof NEWS_TABS)[number]

type UseNewsTabsArgs = {
  hasTopStories?: boolean
}

const isNewsTab = (value: string): value is NewsTab =>
  (NEWS_TABS as readonly string[]).includes(value)

/**
 * The active News tab lives in the URL (`?tab=`), so a link elsewhere can
 * open a tab and a reload keeps it. The default tab (Top stories when its
 * panel is given, else All news) is left out of the URL.
 */
export const useNewsTabs = ({
  hasTopStories = false,
}: UseNewsTabsArgs = {}) => {
  const { tab } = useSearch({ from: '/news' })
  const navigate = useNavigate({ from: '/news' })
  const defaultTab: NewsTab = hasTopStories ? 'top' : 'recent'

  const isAvailable = (value: string | undefined): value is NewsTab =>
    value !== undefined &&
    isNewsTab(value) &&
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
