import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useOnboardingTopics } from './useOnboardingTopics'
import { OnboardingTopics } from '.'

vi.mock('./useOnboardingTopics', () => ({ useOnboardingTopics: vi.fn() }))
const useOnboardingTopicsMock = vi.mocked(useOnboardingTopics)

const baseReturn = {
  tags: [],
  isLoading: false,
  setPreference: vi.fn(),
  save: vi.fn(),
  isSaving: false,
  skip: vi.fn(),
  isSkipping: false,
}

describe('OnboardingTopics', () => {
  beforeEach(() => useOnboardingTopicsMock.mockReset())

  it('renders the onboarding heading', () => {
    useOnboardingTopicsMock.mockReturnValue({ ...baseReturn })
    render(<OnboardingTopics />)
    expect(
      screen.getByRole('heading', { name: 'Choose your topics' }),
    ).toBeInTheDocument()
  })

  it('renders a preference control per tag', () => {
    useOnboardingTopicsMock.mockReturnValue({
      ...baseReturn,
      tags: [
        {
          id: 't1',
          title: 'AI',
          category: { id: 'tech', name: 'Technology' },
          preference: 'normal',
        },
      ],
    })
    render(<OnboardingTopics />)
    expect(screen.getByRole('radiogroup', { name: 'AI' })).toBeInTheDocument()
  })

  it('calls save when "Save & continue" is clicked', async () => {
    const save = vi.fn()
    useOnboardingTopicsMock.mockReturnValue({ ...baseReturn, save })
    render(<OnboardingTopics />)
    await userEvent.click(
      screen.getByRole('button', { name: 'Save & continue' }),
    )
    expect(save).toHaveBeenCalled()
  })

  it('calls skip when "Skip for now" is clicked', async () => {
    const skip = vi.fn()
    useOnboardingTopicsMock.mockReturnValue({ ...baseReturn, skip })
    render(<OnboardingTopics />)
    await userEvent.click(screen.getByRole('button', { name: 'Skip for now' }))
    expect(skip).toHaveBeenCalled()
  })

  it('disables both actions while saving', () => {
    useOnboardingTopicsMock.mockReturnValue({ ...baseReturn, isSaving: true })
    render(<OnboardingTopics />)
    expect(screen.getByRole('button', { name: 'Skip for now' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })
})
