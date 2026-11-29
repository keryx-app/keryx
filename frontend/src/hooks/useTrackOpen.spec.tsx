import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { ReaderEventSource } from '@/api/openapi'
import { sendEntryOpen } from '@/api/readerEvents'

import { useTrackOpen } from './useTrackOpen'

vi.mock('@/api/readerEvents', () => ({ sendEntryOpen: vi.fn() }))

const sendEntryOpenMock = vi.mocked(sendEntryOpen)

const Harness = ({ source }: { source: ReaderEventSource }) => {
  const { openLinkProps } = useTrackOpen(source)
  return (
    <a href="#article" {...openLinkProps('entry-1')}>
      Article
    </a>
  )
}

const link = () => screen.getByRole('link', { name: 'Article' })

// Testing Library has no auxClick helper, so dispatch the event directly.
const auxClick = (element: HTMLElement, button: number) =>
  fireEvent(element, new MouseEvent('auxclick', { bubbles: true, button }))

// Lets a rejected send settle, so an unhandled rejection fails the test.
const flush = () => new Promise((resolve) => setTimeout(resolve, 0))

describe('useTrackOpen', () => {
  beforeEach(() => {
    sendEntryOpenMock.mockReset()
    sendEntryOpenMock.mockResolvedValue(undefined)
  })

  it('sends an open with the entry id and source on click', () => {
    render(<Harness source="feed" />)

    fireEvent.click(link())

    expect(sendEntryOpenMock).toHaveBeenCalledTimes(1)
    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-1', 'feed')
  })

  it('passes the source it was given', () => {
    render(<Harness source="bookmarks" />)

    fireEvent.click(link())

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-1', 'bookmarks')
  })

  it('sends on a ctrl/cmd-click, which opens a new tab', () => {
    render(<Harness source="feed" />)

    fireEvent.click(link(), { ctrlKey: true })
    fireEvent.click(link(), { metaKey: true })

    expect(sendEntryOpenMock).toHaveBeenCalledTimes(2)
  })

  it('sends on a middle-click', () => {
    render(<Harness source="top_stories" />)

    auxClick(link(), 1)

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-1', 'top_stories')
  })

  it('ignores a right-click', () => {
    render(<Harness source="feed" />)

    auxClick(link(), 2)

    expect(sendEntryOpenMock).not.toHaveBeenCalled()
  })

  it('swallows a failed request', async () => {
    sendEntryOpenMock.mockRejectedValueOnce(new Error('boom'))
    render(<Harness source="feed" />)

    expect(() => fireEvent.click(link())).not.toThrow()
    await flush()

    expect(sendEntryOpenMock).toHaveBeenCalledTimes(1)
  })
})
