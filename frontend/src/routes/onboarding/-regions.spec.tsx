import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { RegionOut } from '@/api/openapi'
import { useRegionPreferences } from '@/features/regions/hooks/useRegionPreferences'
import { useCompleteOnboardingMutation } from '@/features/user/api/mutations/useCompleteOnboardingMutation'

import { Route } from './regions'

const navigateMock = vi.fn()

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return { ...actual, useNavigate: () => navigateMock }
})
vi.mock('@/features/regions/hooks/useRegionPreferences', () => ({
  useRegionPreferences: vi.fn(),
}))
vi.mock('@/features/user/api/mutations/useCompleteOnboardingMutation', () => ({
  useCompleteOnboardingMutation: vi.fn(),
}))
// RequireAuth resolves the session against the API; the page is what's
// under test here.
vi.mock('@/features/user/components/RequireAuth', () => ({
  RequireAuth: ({ children }: { children?: ReactNode }) => <>{children}</>,
}))

const useRegionPreferencesMock = vi.mocked(useRegionPreferences)
const useCompleteOnboardingMutationMock = vi.mocked(
  useCompleteOnboardingMutation,
)

const eu: RegionOut = {
  id: 'r-eu',
  name: 'EU',
  kind: 'alliance',
  parent_id: null,
  preference: 'normal',
}

const baseRegions = {
  alliances: [eu],
  areas: [],
  isLoading: false,
  isDirty: false,
  setLevel: vi.fn(),
  save: vi.fn(),
  isSaving: false,
  resync: vi.fn(),
}

const completeMock = vi.fn()

const mockComplete = (isPending = false) =>
  // @ts-expect-error only the fields the page reads matter here
  useCompleteOnboardingMutationMock.mockReturnValue({
    mutate: completeMock,
    isPending,
  })

const renderPage = () => {
  const Page = Route.options.component!
  return render(<Page />)
}

describe('/onboarding/regions', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useRegionPreferencesMock.mockReturnValue({ ...baseRegions })
    mockComplete()
  })

  it('renders as step 2 of 2 with the shared region controls', () => {
    renderPage()

    expect(screen.getByText('Step 2 of 2')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Choose your regions', level: 1 }),
    ).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'EU level' })).toBeInTheDocument()
  })

  it('wires level changes to setLevel', async () => {
    const setLevel = vi.fn()
    useRegionPreferencesMock.mockReturnValue({ ...baseRegions, setLevel })
    renderPage()

    await userEvent.click(screen.getByRole('button', { name: 'EU: Priority' }))
    expect(setLevel).toHaveBeenCalledWith('r-eu', 'priority')
  })

  it('"Save & finish" saves; a successful save completes onboarding', async () => {
    const save = vi.fn()
    useRegionPreferencesMock.mockReturnValue({ ...baseRegions, save })
    renderPage()

    await userEvent.click(screen.getByRole('button', { name: 'Save & finish' }))
    expect(save).toHaveBeenCalled()
    expect(completeMock).not.toHaveBeenCalled()

    const { onSaved } = useRegionPreferencesMock.mock.calls[0][0]!
    onSaved!()
    expect(completeMock).toHaveBeenCalled()
  })

  it('"Skip for now" completes onboarding without saving', async () => {
    const save = vi.fn()
    useRegionPreferencesMock.mockReturnValue({ ...baseRegions, save })
    renderPage()

    await userEvent.click(screen.getByRole('button', { name: 'Skip for now' }))
    expect(completeMock).toHaveBeenCalled()
    expect(save).not.toHaveBeenCalled()
  })

  it('goes to /news once onboarding is complete', () => {
    renderPage()

    const { onSuccess } = useCompleteOnboardingMutationMock.mock.calls[0][0]!
    onSuccess!()
    expect(navigateMock).toHaveBeenCalledWith({ to: '/news' })
  })

  it('disables both actions while saving', () => {
    useRegionPreferencesMock.mockReturnValue({ ...baseRegions, isSaving: true })
    renderPage()

    expect(screen.getByRole('button', { name: 'Skip for now' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })

  it('disables both actions while completing onboarding', () => {
    mockComplete(true)
    renderPage()

    expect(screen.getByRole('button', { name: 'Skip for now' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Save & finish' })).toBeDisabled()
  })
})
