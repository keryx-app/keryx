import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useNewsSourceButton } from './useNewsSourceButton'
import { NewsSourceButton } from '.'

vi.mock('./useNewsSourceButton', () => ({
  useNewsSourceButton: vi.fn(),
}))

const useNewsSourceButtonMock = vi.mocked(useNewsSourceButton)

const baseReturn = {
  open: true,
  setOpen: vi.fn(),
  sources: [],
  isLoading: false,
  selectedIds: new Set<string>(),
  toggleSource: vi.fn(),
  save: vi.fn(),
  isSaving: false,
}

describe('NewsSourceButton', () => {
  beforeEach(() => {
    useNewsSourceButtonMock.mockReset()
  })

  it('renders a button with the text "Sources"', () => {
    useNewsSourceButtonMock.mockReturnValue({ ...baseReturn, open: false })

    render(<NewsSourceButton />)

    expect(screen.getByRole('button', { name: 'Sources' })).toBeInTheDocument()
  })

  it('shows the dialog title, subtitle and selected count', () => {
    useNewsSourceButtonMock.mockReturnValue({
      ...baseReturn,
      selectedIds: new Set(['1', '2', '3']),
    })

    render(<NewsSourceButton />)

    expect(screen.getByText('Your sources')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Toggle a source to add or remove it from your feed. 3 selected.',
      ),
    ).toBeInTheDocument()
  })

  it('shows a loading message while sources are being fetched', () => {
    useNewsSourceButtonMock.mockReturnValue({ ...baseReturn, isLoading: true })

    render(<NewsSourceButton />)

    expect(screen.getByText('Loading sources…')).toBeInTheDocument()
  })

  it('renders a toggle for each available source reflecting selection', () => {
    useNewsSourceButtonMock.mockReturnValue({
      ...baseReturn,
      sources: [
        {
          id: 's1',
          name: 'Example Source',
          feed_url: 'https://example.com/feed',
          feed_type: 'rss',
        },
        {
          id: 's2',
          name: 'Other Source',
          feed_url: 'https://other.com/feed',
          feed_type: 'rss',
        },
      ],
      selectedIds: new Set(['s1']),
    })

    render(<NewsSourceButton />)

    expect(screen.getByRole('switch', { name: 'Example Source' })).toBeChecked()
    expect(
      screen.getByRole('switch', { name: 'Other Source' }),
    ).not.toBeChecked()
  })

  it('calls toggleSource with the source id when its switch is clicked', async () => {
    const toggleSource = vi.fn()
    useNewsSourceButtonMock.mockReturnValue({
      ...baseReturn,
      sources: [
        {
          id: 's1',
          name: 'Example Source',
          feed_url: 'https://example.com/feed',
          feed_type: 'rss',
        },
      ],
      toggleSource,
    })

    render(<NewsSourceButton />)
    await userEvent.click(
      screen.getByRole('switch', { name: 'Example Source' }),
    )

    expect(toggleSource).toHaveBeenCalledWith('s1')
  })

  it('calls save when the save button is clicked', async () => {
    const save = vi.fn()
    useNewsSourceButtonMock.mockReturnValue({ ...baseReturn, save })

    render(<NewsSourceButton />)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    expect(save).toHaveBeenCalled()
  })

  it('disables the save button while saving', () => {
    useNewsSourceButtonMock.mockReturnValue({ ...baseReturn, isSaving: true })

    render(<NewsSourceButton />)

    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })
})
