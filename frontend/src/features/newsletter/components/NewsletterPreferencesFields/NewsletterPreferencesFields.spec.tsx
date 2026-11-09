import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect } from 'react'
import { beforeAll, describe, expect, it, vi } from 'vitest'

import type { NewsletterDraft } from '@/features/newsletter/types'
import type { NewsletterForm } from '@/features/newsletter/hooks/useNewsletterForm'
import { useNewsletterForm } from '@/features/newsletter/hooks/useNewsletterForm'

import { NewsletterPreferencesFields } from '.'

beforeAll(() => {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  Element.prototype.scrollIntoView = vi.fn()
})

const weekly: NewsletterDraft = {
  frequency: 'weekly',
  weekday: 'monday',
  send_hour: 7,
  timezone: 'Europe/Athens',
}

// Renders the fields against a real form, exposing it for assertions.
const renderFields = (
  initial: NewsletterDraft,
  props: {
    nextSend?: string | null
    hasUnsavedChanges?: boolean
    isLoading?: boolean
  } = {},
) => {
  const ref: { form?: NewsletterForm } = {}
  const Harness = () => {
    const form = useNewsletterForm(vi.fn())
    ref.form = form
    useEffect(() => form.reset(initial, { keepDefaultValues: true }), [form])
    return (
      <NewsletterPreferencesFields
        form={form}
        isLoading={props.isLoading ?? false}
        nextSend={props.nextSend ?? null}
        hasUnsavedChanges={props.hasUnsavedChanges ?? false}
      />
    )
  }
  render(<Harness />)
  return () => ref.form!.state.values
}

describe('NewsletterPreferencesFields', () => {
  it('shows a loading message while loading', () => {
    renderFields(weekly, { isLoading: true })

    expect(screen.getByText('Loading newsletter…')).toBeInTheDocument()
    expect(screen.queryByRole('radiogroup')).not.toBeInTheDocument()
  })

  it('shows day, time and timezone for weekly', () => {
    renderFields(weekly)

    expect(screen.getByRole('radio', { name: /^Weekly/ })).toBeChecked()
    expect(screen.getByRole('button', { name: 'Mon' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByRole('combobox', { name: 'Time' })).toBeInTheDocument()
    expect(
      screen.getByRole('combobox', { name: /timezone/i }),
    ).toHaveTextContent('Europe/Athens')
  })

  it('hides the day for daily', async () => {
    renderFields({ ...weekly, frequency: 'daily' })

    expect(screen.queryByRole('group', { name: 'Day' })).not.toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Time' })).toBeInTheDocument()
  })

  it('hides day, time and timezone for off', () => {
    renderFields({ ...weekly, frequency: 'off' })

    expect(screen.queryByRole('group', { name: 'Day' })).not.toBeInTheDocument()
    expect(
      screen.queryByRole('combobox', { name: 'Time' }),
    ).not.toBeInTheDocument()
  })

  it('switching frequency and day updates the form', async () => {
    const values = renderFields(weekly)

    await userEvent.click(screen.getByRole('button', { name: 'Fri' }))
    expect(values().weekday).toBe('friday')

    await userEvent.click(screen.getByRole('radio', { name: /^Daily/ }))
    expect(values().frequency).toBe('daily')
    expect(screen.queryByRole('group', { name: 'Day' })).not.toBeInTheDocument()
  })

  it('picks a send hour', async () => {
    const values = renderFields(weekly)

    await userEvent.click(screen.getByRole('combobox', { name: 'Time' }))
    await userEvent.click(await screen.findByRole('option', { name: '08:00' }))

    expect(values().send_hour).toBe(8)
  })

  it('shows the saved schedule and an unsaved-changes note', () => {
    renderFields(weekly, {
      nextSend: 'Monday 16 Nov, 07:00 (Europe/Athens)',
      hasUnsavedChanges: true,
    })

    expect(
      screen.getByText('Next newsletter: Monday 16 Nov, 07:00 (Europe/Athens)'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'You have unsaved changes. Save to update your schedule.',
      ),
    ).toBeInTheDocument()
  })

  it('says the newsletter is off when nothing is saved', () => {
    renderFields({ ...weekly, frequency: 'off' })

    expect(screen.getByRole('status')).toHaveTextContent(
      'Your newsletter is off.',
    )
  })
})
