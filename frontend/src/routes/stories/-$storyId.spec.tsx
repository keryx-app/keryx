import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { Route } from './$storyId'

// RequireAuth resolves the session against the API; the composition is
// what's under test here.
vi.mock('@/features/user/components/RequireAuth', () => ({
  RequireAuth: ({ children }: { children?: ReactNode }) => <>{children}</>,
}))

// The story page loads its story on its own; it only has to place the slot.
vi.mock('@/features/stories/components/StoryPage', () => ({
  StoryPage: ({
    storyId,
    actions,
  }: {
    storyId: string
    actions: ReactNode
  }) => (
    <main>
      <h1>Story {storyId}</h1>
      {actions}
    </main>
  ),
}))

vi.mock('@/features/story-chat/components/StoryChatPanel', () => ({
  StoryChatPanel: ({
    storyId,
    open,
    onClose,
  }: {
    storyId: string
    open: boolean
    onClose: () => void
  }) =>
    open ? (
      <aside aria-label={`Chat about ${storyId}`}>
        <button onClick={onClose}>Close chat</button>
      </aside>
    ) : null,
}))

const renderRoute = () => {
  vi.spyOn(Route, 'useParams').mockReturnValue({ storyId: 'story-1' })
  const Page = Route.options.component!
  return render(<Page />)
}

describe('/stories/$storyId', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('opens and closes story chat from the story header', async () => {
    renderRoute()
    const ask = screen.getByRole('button', { name: 'Ask about this story' })
    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()

    await userEvent.click(ask)

    expect(
      screen.getByRole('complementary', { name: 'Chat about story-1' }),
    ).toBeInTheDocument()
    expect(ask).toHaveAttribute('aria-expanded', 'true')

    await userEvent.click(screen.getByRole('button', { name: 'Close chat' }))

    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()
    expect(ask).toHaveAttribute('aria-expanded', 'false')
  })
})
