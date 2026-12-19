import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  answerResponse,
  citation,
  jsonResponse,
  sse,
  stubScreen,
} from '../../testFixtures'
import { StoryChatPanel } from './StoryChatPanel'

const done = (remaining: number) =>
  sse('done', {
    citations: [citation('a1', 'Reuters')],
    remaining_today: remaining,
  })

const ANSWER = sse('delta', { text: 'Ministers agreed a cap [a1].' })

describe('StoryChatPanel', () => {
  let fetchMock: ReturnType<typeof vi.fn>

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    stubScreen(true)
  })

  afterEach(() => vi.unstubAllGlobals())

  const renderPanel = (onClose = vi.fn()) => {
    render(<StoryChatPanel storyId="story-1" open onClose={onClose} />)
    return { onClose }
  }

  const panel = () =>
    screen.getByRole('complementary', { name: 'Ask about this story' })

  it('renders nothing while closed', () => {
    render(<StoryChatPanel storyId="story-1" open={false} onClose={vi.fn()} />)

    expect(screen.queryByText('Ask about this story')).not.toBeInTheDocument()
  })

  it('starts with the starters and the coverage note', () => {
    renderPanel()

    expect(
      within(panel()).getByRole('button', { name: "What's the background?" }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        "Answers come from Keryx's coverage of this story; background is marked.",
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/left today/)).not.toBeInTheDocument()
  })

  it('asks a starter and shows the cited answer', async () => {
    fetchMock.mockResolvedValue(answerResponse(ANSWER, done(29)))
    renderPanel()

    await userEvent.click(
      screen.getByRole('button', { name: 'What changed most recently?' }),
    )

    expect(
      await screen.findByRole('link', { name: 'Source 1: Reuters' }),
    ).toHaveAttribute('href', 'https://example.com/a1')
    expect(screen.getByText('What changed most recently?')).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: "What's the background?" }),
    ).not.toBeInTheDocument()
    expect(
      screen.getByText("From Keryx's coverage · background is marked"),
    ).toBeInTheDocument()
    expect(screen.queryByText(/left today/)).not.toBeInTheDocument()
  })

  it('sends a typed question and shows the count once few are left', async () => {
    fetchMock.mockResolvedValue(answerResponse(ANSWER, done(8)))
    renderPanel()

    await userEvent.type(
      screen.getByRole('textbox', { name: 'Your question' }),
      'Who objected?',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))

    expect(await screen.findByText('8 left today')).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Your question' })).toHaveValue(
      '',
    )
  })

  it('disables the input with the reset time once the limit is reached', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(429, { resets_at: '2026-12-20T00:00:00+00:00' }),
    )
    renderPanel()

    await userEvent.click(
      screen.getByRole('button', { name: 'Who are the key players?' }),
    )

    expect(
      await screen.findByText("You've used today's questions"),
    ).toBeInTheDocument()
    expect(screen.getByText(/You can ask again from/)).toBeInTheDocument()
    expect(
      screen.getByRole('textbox', { name: 'Your question' }),
    ).toBeDisabled()
    expect(screen.getByText('0 left today')).toBeInTheDocument()
  })

  it('offers Retry when an answer is cut off', async () => {
    fetchMock
      .mockResolvedValueOnce(
        answerResponse(
          sse('delta', { text: 'Ministers ' }),
          sse('error', { code: 'cut_off', message: 'Cut off' }),
        ),
      )
      .mockResolvedValueOnce(answerResponse(ANSWER, done(28)))
    renderPanel()
    await userEvent.click(
      screen.getByRole('button', { name: "What's the background?" }),
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Retry' }))

    expect(
      await screen.findByRole('link', { name: 'Source 1: Reuters' }),
    ).toBeInTheDocument()
    expect(screen.queryByText('Answer cut off')).not.toBeInTheDocument()
  })

  it('offers Retry when the answer could not start', async () => {
    fetchMock.mockResolvedValue(jsonResponse(503))
    renderPanel()

    await userEvent.click(
      screen.getByRole('button', { name: "What's the background?" }),
    )

    expect(
      await screen.findByText("Couldn't answer just now"),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })

  it('starts a new chat when this one is full', async () => {
    fetchMock.mockResolvedValue(jsonResponse(409))
    renderPanel()
    await userEvent.click(
      screen.getByRole('button', { name: "What's the background?" }),
    )
    const notice = (await screen.findByText('This chat is full')).parentElement!

    await userEvent.click(
      within(notice).getByRole('button', { name: 'New chat' }),
    )

    expect(
      screen.getByRole('button', { name: "What's the background?" }),
    ).toBeInTheDocument()
  })

  it('says when the story is gone', async () => {
    fetchMock.mockResolvedValue(jsonResponse(404))
    renderPanel()

    await userEvent.click(
      screen.getByRole('button', { name: "What's the background?" }),
    )

    expect(
      await screen.findByText('This story is no longer available'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('textbox', { name: 'Your question' }),
    ).toBeDisabled()
  })

  it('closes from the header', async () => {
    const { onClose } = renderPanel()

    await userEvent.click(screen.getByRole('button', { name: 'Close chat' }))

    expect(onClose).toHaveBeenCalledOnce()
  })

  it('opens as a bottom sheet on phones', async () => {
    stubScreen(false)
    renderPanel()

    const dialog = await screen.findByRole('dialog', {
      name: 'Ask about this story',
    })
    expect(
      within(dialog).getByRole('button', { name: "What's the background?" }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()
  })
})
