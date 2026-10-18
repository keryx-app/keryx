import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { TagPreference } from '@/api/openapi'
import type * as TopicPreferencesModule from '@/features/tags/components/TopicPreferences'
import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'

import { PreferencesPage } from '.'

vi.mock(
  '@/features/tags/components/TopicPreferences',
  async (importOriginal) => {
    const actual = await importOriginal<typeof TopicPreferencesModule>()
    return { ...actual, useTopicPreferences: vi.fn() }
  },
)

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={to}>{children}</a>
    ),
  }
})

const useTopicPreferencesMock = vi.mocked(useTopicPreferences)

const baseReturn = {
  tags: [],
  isLoading: false,
  setPreference: vi.fn(),
  save: vi.fn(),
  isSaving: false,
  resync: vi.fn(),
}

const tag = (
  id: string,
  title: string,
  name: string,
  preference: TagPreference = 'normal',
) => ({ id, title, category: { id: name.toLowerCase(), name }, preference })

describe('PreferencesPage', () => {
  beforeEach(() => useTopicPreferencesMock.mockReset())

  it('renders the Preferences header and a link back to news', () => {
    useTopicPreferencesMock.mockReturnValue(baseReturn)
    render(<PreferencesPage activeTab="topics" />)

    expect(
      screen.getByRole('heading', { name: 'Preferences', level: 1 }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /back to news/i })).toHaveAttribute(
      'href',
      '/news',
    )
  })

  it('renders the Topics sidebar entry and the Topics panel heading', () => {
    useTopicPreferencesMock.mockReturnValue(baseReturn)
    render(<PreferencesPage activeTab="topics" />)

    expect(screen.getByRole('link', { name: 'Topics' })).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Topics', level: 2 }),
    ).toBeInTheDocument()
  })

  it('renders a 3-way control per tag from useTopicPreferences', () => {
    useTopicPreferencesMock.mockReturnValue({
      ...baseReturn,
      tags: [tag('t1', 'AI', 'Technology', 'priority')],
    })
    render(<PreferencesPage activeTab="topics" />)

    expect(screen.getByRole('radio', { name: 'AI: Priority' })).toBeChecked()
  })

  it('calls save when Save is clicked', async () => {
    const save = vi.fn()
    useTopicPreferencesMock.mockReturnValue({ ...baseReturn, save })
    render(<PreferencesPage activeTab="topics" />)

    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(save).toHaveBeenCalled()
  })

  it('calls resync when Discard is clicked', async () => {
    const resync = vi.fn()
    useTopicPreferencesMock.mockReturnValue({ ...baseReturn, resync })
    render(<PreferencesPage activeTab="topics" />)

    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
    expect(resync).toHaveBeenCalled()
  })

  it('disables Discard and Save while saving', () => {
    useTopicPreferencesMock.mockReturnValue({ ...baseReturn, isSaving: true })
    render(<PreferencesPage activeTab="topics" />)

    expect(screen.getByRole('button', { name: 'Discard' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })

  it('renders the Regions sidebar entry and a placeholder panel for the regions tab', () => {
    useTopicPreferencesMock.mockReturnValue(baseReturn)
    render(<PreferencesPage activeTab="regions" />)

    expect(screen.getByRole('link', { name: 'Regions' })).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Regions', level: 2 }),
    ).toBeInTheDocument()
  })

  it('hides the Save/Discard header buttons on the regions tab', () => {
    useTopicPreferencesMock.mockReturnValue(baseReturn)
    render(<PreferencesPage activeTab="regions" />)

    expect(
      screen.queryByRole('button', { name: 'Save' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Discard' }),
    ).not.toBeInTheDocument()
  })
})
