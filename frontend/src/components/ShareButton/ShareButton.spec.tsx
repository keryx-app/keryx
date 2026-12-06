import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ShareButton } from '.'

const URL_ = 'https://keryx.example/s/story-1'
const TITLE = 'Lisbon transit strike'

const setShare = (share: Navigator['share'] | undefined) => {
  Object.defineProperty(navigator, 'share', {
    value: share,
    configurable: true,
    writable: true,
  })
}

const setClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', {
    value: { writeText },
    configurable: true,
  })
}

const renderButton = (props: Partial<Parameters<typeof ShareButton>[0]> = {}) =>
  render(
    <ShareButton url={URL_} title={TITLE} label="Share story" {...props} />,
  )

describe('ShareButton', () => {
  beforeEach(() => {
    setShare(undefined)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('renders an icon button with the given name', () => {
    renderButton()

    const button = screen.getByRole('button', { name: 'Share story' })
    expect(button.textContent).toBe('')
  })

  it('shows the word Share in the labelled variant', () => {
    renderButton({ variant: 'labelled' })

    expect(
      screen.getByRole('button', { name: 'Share story' }),
    ).toHaveTextContent('Share')
  })

  describe('without a native share sheet', () => {
    it('opens a popover with the link and the share links', async () => {
      renderButton()

      await userEvent.click(screen.getByRole('button', { name: 'Share story' }))

      expect(await screen.findByRole('textbox', { name: 'Link' })).toHaveValue(
        URL_,
      )
      expect(screen.getByRole('link', { name: 'WhatsApp' })).toHaveAttribute(
        'href',
        `https://wa.me/?text=${encodeURIComponent(`${TITLE} ${URL_}`)}`,
      )
      expect(screen.getByRole('link', { name: 'Telegram' })).toHaveAttribute(
        'href',
        `https://t.me/share/url?url=${encodeURIComponent(URL_)}&text=${encodeURIComponent(TITLE)}`,
      )
      expect(screen.getByRole('link', { name: 'Email' })).toHaveAttribute(
        'href',
        `mailto:?subject=${encodeURIComponent(TITLE)}&body=${encodeURIComponent(URL_)}`,
      )
      expect(screen.getByText(/For Signal and other apps/)).toBeInTheDocument()
    })

    it('copies the link and says so, then resets', async () => {
      const writeText = vi.fn().mockResolvedValue(undefined)
      renderButton()
      await userEvent.click(screen.getByRole('button', { name: 'Share story' }))
      setClipboard(writeText)

      vi.useFakeTimers({ shouldAdvanceTime: true })
      await userEvent.click(
        await screen.findByRole('button', { name: 'Copy link' }),
      )

      expect(writeText).toHaveBeenCalledWith(URL_)
      expect(screen.getByRole('button', { name: 'Copied' })).toBeInTheDocument()

      await act(() => vi.advanceTimersByTimeAsync(2000))
      expect(
        screen.getByRole('button', { name: 'Copy link' }),
      ).toBeInTheDocument()
    })

    it('tells the reader when copying fails', async () => {
      renderButton()
      await userEvent.click(screen.getByRole('button', { name: 'Share story' }))
      setClipboard(vi.fn().mockRejectedValue(new Error('denied')))

      await userEvent.click(
        await screen.findByRole('button', { name: 'Copy link' }),
      )

      expect(await screen.findByRole('alert')).toHaveTextContent(
        "Couldn't copy",
      )
    })
  })

  describe('with a native share sheet', () => {
    it('opens the share sheet instead of the popover', async () => {
      const share = vi.fn().mockResolvedValue(undefined)
      setShare(share)
      renderButton()

      await userEvent.click(screen.getByRole('button', { name: 'Share story' }))

      expect(share).toHaveBeenCalledWith({ title: TITLE, url: URL_ })
      expect(screen.queryByRole('textbox', { name: 'Link' })).toBeNull()
    })

    it('does nothing when the reader cancels the share sheet', async () => {
      setShare(
        vi.fn().mockRejectedValue(new DOMException('cancelled', 'AbortError')),
      )
      renderButton()

      await userEvent.click(screen.getByRole('button', { name: 'Share story' }))

      expect(screen.queryByRole('textbox', { name: 'Link' })).toBeNull()
    })

    it('falls back to the popover when the share sheet fails', async () => {
      setShare(
        vi
          .fn()
          .mockRejectedValue(new DOMException('blocked', 'NotAllowedError')),
      )
      renderButton()

      await userEvent.click(screen.getByRole('button', { name: 'Share story' }))

      expect(
        await screen.findByRole('textbox', { name: 'Link' }),
      ).toBeInTheDocument()
    })
  })
})
