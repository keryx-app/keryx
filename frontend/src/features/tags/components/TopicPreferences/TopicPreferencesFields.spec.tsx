import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { TagPreference } from '@/api/openapi'

import { TopicPreferencesFields } from './TopicPreferencesFields'

const tag = (
  id: string,
  title: string,
  name: string,
  preference: TagPreference = 'normal',
) => ({ id, title, category: { id: name.toLowerCase(), name }, preference })

describe('TopicPreferencesFields', () => {
  it('shows a loading message while topics load', () => {
    render(
      <TopicPreferencesFields
        tags={[]}
        isLoading
        onPreferenceChange={vi.fn()}
      />,
    )
    expect(screen.getByText('Loading topics…')).toBeInTheDocument()
  })

  it('renders a 3-way control per tag with the current value checked', () => {
    render(
      <TopicPreferencesFields
        tags={[tag('t1', 'AI', 'Technology', 'priority')]}
        isLoading={false}
        onPreferenceChange={vi.fn()}
      />,
    )
    const group = screen.getByRole('radiogroup', { name: 'AI' })
    expect(
      within(group).getByRole('radio', { name: 'AI: Priority' }),
    ).toBeChecked()
    expect(
      within(group).getByRole('radio', { name: 'AI: Normal' }),
    ).not.toBeChecked()
  })

  it('groups tags under their category heading, sorted by category then title', () => {
    render(
      <TopicPreferencesFields
        tags={[
          tag('t1', 'Football', 'Sports'),
          tag('t2', 'AI', 'Technology'),
          tag('t3', 'Cricket', 'Sports'),
        ]}
        isLoading={false}
        onPreferenceChange={vi.fn()}
      />,
    )
    expect(
      screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent),
    ).toEqual(['Sports', 'Technology'])
  })

  it('calls onPreferenceChange with the tag id and chosen value', async () => {
    const onPreferenceChange = vi.fn()
    render(
      <TopicPreferencesFields
        tags={[tag('t1', 'AI', 'Technology', 'normal')]}
        isLoading={false}
        onPreferenceChange={onPreferenceChange}
      />,
    )
    await userEvent.click(screen.getByRole('radio', { name: 'AI: Muted' }))
    expect(onPreferenceChange).toHaveBeenCalledWith('t1', 'muted')
  })
})
