import type { ReactNode } from 'react'
import { render } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useCurrentBriefing } from '@/features/briefing/api/useCurrentBriefing'
import { BriefingPage } from '@/features/briefing/components/BriefingPage'
import { makeBriefing } from '@/features/briefing/testFixtures'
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
vi.mock('@/features/briefing/api/useCurrentBriefing', () => ({
  useCurrentBriefing: vi.fn(),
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
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(useCurrentBriefing).mockReturnValue({
      briefing: makeBriefing({ new_count: 3 }),
      isLoading: false,
      isError: false,
    })
  })

  it('fills the Briefing slot and badges it with the new count', () => {
    const News = Route.options.component!
    render(<News />)

    const props = vi.mocked(NewsTabs).mock.calls[0][0]
    expect(props.briefingBadge).toBe(3)
    render(<>{props.briefingPanel}</>)
    expect(vi.mocked(BriefingPage)).toHaveBeenCalled()
  })
})
