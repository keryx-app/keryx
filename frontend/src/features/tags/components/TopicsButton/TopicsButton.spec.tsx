import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useTopicsButton } from './useTopicsButton'
import { TopicsButton } from '.'

vi.mock('./useTopicsButton', () => ({
  useTopicsButton: vi.fn(),
}))

const useTopicsButtonMock = vi.mocked(useTopicsButton)

const baseReturn = {
  open: true,
  setOpen: vi.fn(),
  tags: [],
  isLoading: false,
  selectedIds: new Set<string>(),
  toggleTag: vi.fn(),
  save: vi.fn(),
  isSaving: false,
}

describe('TopicsButton', () => {
  beforeEach(() => {
    useTopicsButtonMock.mockReset()
  })

  it('renders a button with the text "Topics"', () => {
    useTopicsButtonMock.mockReturnValue({ ...baseReturn, open: false })

    render(<TopicsButton />)

    expect(screen.getByRole('button', { name: 'Topics' })).toBeInTheDocument()
  })

  it('shows the dialog title, subtitle and selected count', () => {
    useTopicsButtonMock.mockReturnValue({
      ...baseReturn,
      selectedIds: new Set(['1', '2', '3']),
    })

    render(<TopicsButton />)

    expect(screen.getByText('Your topics')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Toggle a topic to add or remove it from your interests. 3 selected.',
      ),
    ).toBeInTheDocument()
  })

  it('shows a loading message while topics are being fetched', () => {
    useTopicsButtonMock.mockReturnValue({ ...baseReturn, isLoading: true })

    render(<TopicsButton />)

    expect(screen.getByText('Loading topics…')).toBeInTheDocument()
  })

  it('renders a toggle for each available tag reflecting selection', () => {
    useTopicsButtonMock.mockReturnValue({
      ...baseReturn,
      tags: [
        {
          id: 't1',
          title: 'AI',
          category: { id: 'c1', name: 'Technology' },
        },
        {
          id: 't2',
          title: 'Football',
          category: { id: 'c2', name: 'Sports' },
        },
      ],
      selectedIds: new Set(['t1']),
    })

    render(<TopicsButton />)

    expect(screen.getByRole('switch', { name: 'AI' })).toBeChecked()
    expect(screen.getByRole('switch', { name: 'Football' })).not.toBeChecked()
  })

  it('groups tags under their category heading, sorted by category name then tag title', () => {
    useTopicsButtonMock.mockReturnValue({
      ...baseReturn,
      tags: [
        { id: 't1', title: 'Football', category: { id: 'c1', name: 'Sports' } },
        { id: 't2', title: 'AI', category: { id: 'c2', name: 'Technology' } },
        { id: 't3', title: 'Cricket', category: { id: 'c1', name: 'Sports' } },
      ],
    })

    render(<TopicsButton />)

    const headings = screen.getAllByRole('heading', { level: 3 })
    expect(headings.map((heading) => heading.textContent)).toEqual([
      'Sports',
      'Technology',
    ])

    const sportsGroup = screen
      .getByRole('heading', { name: 'Sports' })
      .closest('div')!
    // Sorted alphabetically within the group: Cricket before Football.
    expect(
      within(sportsGroup)
        .getAllByRole('switch')
        .map((el) => el.getAttribute('aria-label')),
    ).toEqual(['Cricket', 'Football'])
    expect(
      within(sportsGroup).queryByRole('switch', { name: 'AI' }),
    ).not.toBeInTheDocument()
  })

  it('calls toggleTag with the tag id when its switch is clicked', async () => {
    const toggleTag = vi.fn()
    useTopicsButtonMock.mockReturnValue({
      ...baseReturn,
      tags: [
        {
          id: 't1',
          title: 'AI',
          category: { id: 'c1', name: 'Technology' },
        },
      ],
      toggleTag,
    })

    render(<TopicsButton />)
    await userEvent.click(screen.getByRole('switch', { name: 'AI' }))

    expect(toggleTag).toHaveBeenCalledWith('t1')
  })

  it('calls save when the save button is clicked', async () => {
    const save = vi.fn()
    useTopicsButtonMock.mockReturnValue({ ...baseReturn, save })

    render(<TopicsButton />)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    expect(save).toHaveBeenCalled()
  })

  it('disables the save button while saving', () => {
    useTopicsButtonMock.mockReturnValue({ ...baseReturn, isSaving: true })

    render(<TopicsButton />)

    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })
})
