import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { OnboardingStepCard } from '.'

const renderCard = (
  overrides: Partial<Parameters<typeof OnboardingStepCard>[0]> = {},
) =>
  render(
    <OnboardingStepCard
      step={1}
      totalSteps={2}
      title="Choose your topics"
      description="Tell us what to prioritise."
      submitLabel="Save & continue"
      isSaving={false}
      disabled={false}
      onSkip={vi.fn()}
      onSubmit={vi.fn()}
      {...overrides}
    >
      <p>step body</p>
    </OnboardingStepCard>,
  )

describe('OnboardingStepCard', () => {
  it('renders the step label, heading, description and body', () => {
    renderCard()

    expect(screen.getByText('Step 1 of 2')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Choose your topics', level: 1 }),
    ).toBeInTheDocument()
    expect(screen.getByText('Tell us what to prioritise.')).toBeInTheDocument()
    expect(screen.getByText('step body')).toBeInTheDocument()
  })

  it('calls onSubmit and onSkip from its buttons', async () => {
    const onSubmit = vi.fn()
    const onSkip = vi.fn()
    renderCard({ onSubmit, onSkip })

    await userEvent.click(
      screen.getByRole('button', { name: 'Save & continue' }),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Skip for now' }))

    expect(onSubmit).toHaveBeenCalledTimes(1)
    expect(onSkip).toHaveBeenCalledTimes(1)
  })

  it('shows "Saving…" while saving', () => {
    renderCard({ isSaving: true, disabled: true })
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })

  it('disables both actions when disabled', () => {
    renderCard({ disabled: true })
    expect(screen.getByRole('button', { name: 'Skip for now' })).toBeDisabled()
    expect(
      screen.getByRole('button', { name: 'Save & continue' }),
    ).toBeDisabled()
  })
})
