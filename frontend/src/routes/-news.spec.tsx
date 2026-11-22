import type { ReactNode } from 'react'
import { render } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useBriefingEvents } from '@/features/briefing/api/useBriefingEvents'
import { BriefingPage } from '@/features/briefing/components/BriefingPage'
import { useBriefingTab } from '@/features/briefing/hooks/useBriefingTab'
import { NewsTabs } from '@/features/news/components/NewsTabs'

import { Route } from './news'

vi.mock('@/features/user/components/RequireAuth', () => ({
  RequireAuth: ({ children }: { children: ReactNode }) => <>{children}</>,
}))
vi.mock('@/features/news/components/HidePaywalledToggle', () => ({
  HidePaywalledToggle: () => null,
}))
vi.mock('@/features/news/components/NewsTabs', () => ({
  NewsTabs: vi.fn(() => null),
}))
vi.mock('@/features/briefing/components/BriefingPage', () => ({
  BriefingPage: vi.fn(() => null),
}))
vi.mock('@/features/briefing/api/useBriefingEvents', () => ({
  useBriefingEvents: vi.fn(),
}))
vi.mock('@/features/briefing/hooks/useBriefingTab', () => ({
  useBriefingTab: vi.fn(),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={to}>{children}</a>
    ),
  }
})

describe('/news route', () => {
  const showNextBriefing = vi.fn()

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(useBriefingTab).mockReturnValue({ badge: 3, showNextBriefing })
  })

  it('fills the Briefing slot, badges it and loads the next briefing on tap', () => {
    const News = Route.options.component!
    render(<News />)

    const props = vi.mocked(NewsTabs).mock.calls[0][0]
    expect(props.briefingBadge).toBe(3)
    expect(props.onBriefingTabClick).toBe(showNextBriefing)
    render(<>{props.briefingPanel}</>)
    expect(vi.mocked(BriefingPage)).toHaveBeenCalled()
  })

  it('keeps the Briefing live while News is open', () => {
    const News = Route.options.component!
    render(<News />)
    expect(vi.mocked(useBriefingEvents)).toHaveBeenCalled()
  })
})
