import type { ReactNode } from 'react'
import type * as ReactRouter from '@tanstack/react-router'
import { render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { StoryMarker } from './StoryMarker'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({
      to,
      params,
      hash,
      children,
      ...rest
    }: {
      to: string
      params?: Record<string, string>
      hash?: string
      children?: ReactNode
      'aria-label'?: string
      className?: string
    }) => {
      const path = Object.entries(params ?? {}).reduce(
        (url, [key, value]) => url.replace('$' + key, value),
        to,
      )
      return (
        <a href={hash ? path + '#' + hash : path} {...rest}>
          {children}
        </a>
      )
    },
  }
})

const EARLIER = [
  {
    id: 'u23',
    headline: 'Senators demand an inquiry into Nvidia',
    date: '2026-11-23T09:00:00Z',
  },
  {
    id: 'u20',
    headline: 'Huang resigns amid affairs and intelligence scandal',
    date: '2026-11-20T09:00:00Z',
  },
]

describe('StoryMarker', () => {
  it('names the story and lists the earlier updates with their dates', () => {
    render(
      <StoryMarker
        title="Jensen Huang scandal at Nvidia"
        updateCount={3}
        earlierUpdates={EARLIER}
      />,
    )

    const marker = screen.getByRole('complementary', {
      name: 'Part of Jensen Huang scandal at Nvidia',
    })
    const items = within(marker).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent('23 Nov')
    expect(items[0]).toHaveTextContent('Senators demand an inquiry into Nvidia')
    expect(items[1]).toHaveTextContent('20 Nov')
    expect(within(items[0]).getByText('23 Nov')).toHaveAttribute(
      'datetime',
      '2026-11-23T09:00:00Z',
    )
    expect(screen.queryByText(/more update/)).not.toBeInTheDocument()
  })

  it('counts the updates it does not list', () => {
    render(
      <StoryMarker
        title="Jensen Huang scandal at Nvidia"
        updateCount={5}
        earlierUpdates={EARLIER}
      />,
    )

    expect(screen.getByText('+2 more updates')).toBeInTheDocument()
  })

  it('uses the singular for one unlisted update', () => {
    render(
      <StoryMarker
        title="East Coast port strike"
        updateCount={3}
        earlierUpdates={EARLIER.slice(0, 1)}
      />,
    )

    expect(screen.getByText('+1 more update')).toBeInTheDocument()
  })

  it('shows only the title and count when no earlier update is listed', () => {
    render(
      <StoryMarker
        title="East Coast port strike"
        updateCount={2}
        earlierUpdates={[]}
      />,
    )

    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.getByText('+1 more update')).toBeInTheDocument()
  })

  it('takes a label instead of the title and counts every update shown', () => {
    render(
      <StoryMarker
        title="Jensen Huang scandal at Nvidia"
        label="Earlier in this story"
        updateCount={5}
        shownUpdateCount={2}
        earlierUpdates={EARLIER.slice(1)}
      />,
    )

    expect(
      screen.getByRole('complementary', { name: 'Earlier in this story' }),
    ).toHaveTextContent('Earlier in this story')
    expect(screen.queryByText('Part of')).not.toBeInTheDocument()
    expect(screen.getByText('+2 more updates')).toBeInTheDocument()
  })

  it('links to the story page when given its id', () => {
    render(
      <StoryMarker
        storyId="story-9"
        title="Jensen Huang scandal at Nvidia"
        updateCount={2}
        earlierUpdates={EARLIER.slice(0, 1)}
      />,
    )

    expect(
      screen.getByRole('link', {
        name: 'View story: Jensen Huang scandal at Nvidia',
      }),
    ).toHaveAttribute('href', '/stories/story-9')
  })

  it('has no link without a story id', () => {
    render(
      <StoryMarker
        title="Jensen Huang scandal at Nvidia"
        updateCount={2}
        earlierUpdates={EARLIER.slice(0, 1)}
      />,
    )

    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })
})
