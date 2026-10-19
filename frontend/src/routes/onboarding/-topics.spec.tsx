import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as TopicPreferencesModule from '@/features/tags/components/TopicPreferences'
import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'

import { Route } from './topics'

const navigateMock = vi.fn()

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return { ...actual, useNavigate: () => navigateMock }
})
vi.mock(
  '@/features/tags/components/TopicPreferences',
  async (importOriginal) => {
    const actual = await importOriginal<typeof TopicPreferencesModule>()
    return { ...actual, useTopicPreferences: vi.fn() }
  },
)
vi.mock('@/features/user/components/RequireAuth', () => ({
  RequireAuth: ({ children }: { children?: ReactNode }) => <>{children}</>,
}))

const useTopicPreferencesMock = vi.mocked(useTopicPreferences)

const baseTopics = {
  tags: [
    {
      id: 't1',
      title: 'AI',
      category: { id: 'tech', name: 'Technology' },
      preference: 'normal' as const,
    },
  ],
  isLoading: false,
  setPreference: vi.fn(),
  save: vi.fn(),
  isSaving: false,
  resync: vi.fn(),
}

const renderPage = () => {
  const Page = Route.options.component!
  return render(<Page />)
}

describe('/onboarding/topics', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useTopicPreferencesMock.mockReturnValue({ ...baseTopics })
  })

  it('renders as step 1 of 2 with a control per topic', () => {
    renderPage()

    expect(screen.getByText('Step 1 of 2')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Choose your topics', level: 1 }),
    ).toBeInTheDocument()
    expect(screen.getByRole('radiogroup', { name: 'AI' })).toBeInTheDocument()
  })

  it('"Save & continue" saves; a successful save goes to the regions step', async () => {
    const save = vi.fn()
    useTopicPreferencesMock.mockReturnValue({ ...baseTopics, save })
    renderPage()

    await userEvent.click(
      screen.getByRole('button', { name: 'Save & continue' }),
    )
    expect(save).toHaveBeenCalled()
    expect(navigateMock).not.toHaveBeenCalled()

    const { onSaved } = useTopicPreferencesMock.mock.calls[0][0]!
    onSaved!()
    expect(navigateMock).toHaveBeenCalledWith({ to: '/onboarding/regions' })
  })

  it('"Skip for now" goes to the regions step without saving', async () => {
    const save = vi.fn()
    useTopicPreferencesMock.mockReturnValue({ ...baseTopics, save })
    renderPage()

    await userEvent.click(screen.getByRole('button', { name: 'Skip for now' }))
    expect(navigateMock).toHaveBeenCalledWith({ to: '/onboarding/regions' })
    expect(save).not.toHaveBeenCalled()
  })

  it('disables both actions while saving', () => {
    useTopicPreferencesMock.mockReturnValue({ ...baseTopics, isSaving: true })
    renderPage()

    expect(screen.getByRole('button', { name: 'Skip for now' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })
})
