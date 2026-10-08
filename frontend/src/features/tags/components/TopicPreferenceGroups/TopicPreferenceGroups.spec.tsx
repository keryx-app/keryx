import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { TagPreference } from '@/api/openapi'

import { TopicPreferenceGroups } from './TopicPreferenceGroups'

const tag = (
  id: string,
  title: string,
  name: string,
  preference: TagPreference = 'normal',
) => ({ id, title, category: { id: name.toLowerCase(), name }, preference })

describe('TopicPreferenceGroups', () => {
  it('shows a loading message while topics load', () => {
    render(
      <TopicPreferenceGroups
        tags={[]}
        isLoading
        onPreferenceChange={vi.fn()}
      />,
    )
    expect(screen.getByText('Loading topics…')).toBeInTheDocument()
  })

  it('renders one card per category, each with a heading and a status label', () => {
    render(
      <TopicPreferenceGroups
        tags={[
          tag('t1', 'Football', 'Sports', 'priority'),
          tag('t2', 'AI', 'Technology'),
        ]}
        isLoading={false}
        onPreferenceChange={vi.fn()}
      />,
    )

    expect(
      screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent),
    ).toEqual(['Sports', 'Technology'])

    const sports = screen
      .getByRole('heading', { name: 'Sports' })
      .closest('div')!
    expect(within(sports).getByText('1 priority')).toBeInTheDocument()

    const technology = screen
      .getByRole('heading', { name: 'Technology' })
      .closest('div')!
    expect(within(technology).getByText('All normal')).toBeInTheDocument()
  })

  it('summarises a category with both muted and priority tags', () => {
    render(
      <TopicPreferenceGroups
        tags={[
          tag('t1', 'Football', 'Sports', 'priority'),
          tag('t2', 'Cricket', 'Sports', 'muted'),
        ]}
        isLoading={false}
        onPreferenceChange={vi.fn()}
      />,
    )

    const sports = screen
      .getByRole('heading', { name: 'Sports' })
      .closest('div')!
    expect(within(sports).getByText('1 priority, 1 muted')).toBeInTheDocument()
  })

  it('renders a 3-way control per tag with the current value checked', () => {
    render(
      <TopicPreferenceGroups
        tags={[tag('t1', 'AI', 'Technology', 'priority')]}
        isLoading={false}
        onPreferenceChange={vi.fn()}
      />,
    )
    const group = screen.getByRole('radiogroup', { name: 'AI' })
    expect(
      within(group).getByRole('radio', { name: 'AI: Priority' }),
    ).toBeChecked()
  })

  it('calls onPreferenceChange with the tag id and chosen value', async () => {
    const onPreferenceChange = vi.fn()
    render(
      <TopicPreferenceGroups
        tags={[tag('t1', 'AI', 'Technology', 'normal')]}
        isLoading={false}
        onPreferenceChange={onPreferenceChange}
      />,
    )
    await userEvent.click(screen.getByRole('radio', { name: 'AI: Muted' }))
    expect(onPreferenceChange).toHaveBeenCalledWith('t1', 'muted')
  })

  it('splits categories into two columns, rendering the left column fully before the right', () => {
    render(
      <TopicPreferenceGroups
        tags={[
          tag('t1', 'Football', 'Business'),
          tag('t2', 'AI', 'Sports'),
          tag('t3', 'Cricket', 'Technology'),
        ]}
        isLoading={false}
        onPreferenceChange={vi.fn()}
      />,
    )
    // Categories sort alphabetically (Business, Sports, Technology), then
    // split by index parity: left gets indices 0 and 2 (Business,
    // Technology), right gets index 1 (Sports). The left column's <div>
    // renders before the right column's, so DOM order is left-then-right —
    // this is what actually proves the split, not just re-deriving the
    // same index math the component uses.
    expect(
      screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent),
    ).toEqual(['Business', 'Technology', 'Sports'])
  })
})
