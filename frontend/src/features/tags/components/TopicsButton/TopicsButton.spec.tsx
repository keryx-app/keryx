import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { TagPreference } from '@/api/openapi'

import { useTopicsButton } from './useTopicsButton'
import { TopicsButton } from '.'

vi.mock('./useTopicsButton', () => ({ useTopicsButton: vi.fn() }))
const useTopicsButtonMock = vi.mocked(useTopicsButton)

const baseReturn = {
  open: true,
  setOpen: vi.fn(),
  tags: [],
  isLoading: false,
  setPreference: vi.fn(),
  save: vi.fn(),
  isSaving: false,
}

const tag = (
  id: string,
  title: string,
  name: string,
  preference: TagPreference = 'normal',
) => ({
  id,
  title,
  category: { id: name.toLowerCase(), name },
  preference,
})

describe('TopicsButton', () => {
  beforeEach(() => useTopicsButtonMock.mockReset())

  it('renders the Topics trigger button', () => {
    useTopicsButtonMock.mockReturnValue({ ...baseReturn, open: false })
    render(<TopicsButton />)
    expect(screen.getByRole('button', { name: 'Topics' })).toBeInTheDocument()
  })

  it('shows a loading message while topics load', () => {
    useTopicsButtonMock.mockReturnValue({ ...baseReturn, isLoading: true })
    render(<TopicsButton />)
    expect(screen.getByText('Loading topics…')).toBeInTheDocument()
  })

  it('renders a 3-way preference control per tag with the current value checked', () => {
    useTopicsButtonMock.mockReturnValue({
      ...baseReturn,
      tags: [tag('t1', 'AI', 'Technology', 'priority')],
    })
    render(<TopicsButton />)

    const group = screen.getByRole('radiogroup', { name: 'AI' })
    expect(
      within(group).getByRole('radio', { name: 'AI: Priority' }),
    ).toBeChecked()
    expect(
      within(group).getByRole('radio', { name: 'AI: Normal' }),
    ).not.toBeChecked()
    expect(
      within(group).getByRole('radio', { name: 'AI: Muted' }),
    ).not.toBeChecked()
  })

  it('groups tags under their category heading, sorted by category then title', () => {
    useTopicsButtonMock.mockReturnValue({
      ...baseReturn,
      tags: [
        tag('t1', 'Football', 'Sports'),
        tag('t2', 'AI', 'Technology'),
        tag('t3', 'Cricket', 'Sports'),
      ],
    })
    render(<TopicsButton />)

    expect(
      screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent),
    ).toEqual(['Sports', 'Technology'])
    const sports = screen
      .getByRole('heading', { name: 'Sports' })
      .closest('div')!
    expect(
      within(sports)
        .getAllByRole('radiogroup')
        .map((el) => el.getAttribute('aria-label')),
    ).toEqual(['Cricket', 'Football'])
  })

  it('calls setPreference with the tag id and chosen value', async () => {
    const setPreference = vi.fn()
    useTopicsButtonMock.mockReturnValue({
      ...baseReturn,
      tags: [tag('t1', 'AI', 'Technology', 'normal')],
      setPreference,
    })
    render(<TopicsButton />)

    await userEvent.click(screen.getByRole('radio', { name: 'AI: Muted' }))

    expect(setPreference).toHaveBeenCalledWith('t1', 'muted')
  })

  it('calls save when Save is clicked', async () => {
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
