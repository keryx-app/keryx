import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useTagPills } from './useTagPills'
import { TagPills } from '.'

vi.mock('./useTagPills', () => ({
  useTagPills: vi.fn(),
}))

const useTagPillsMock = vi.mocked(useTagPills)

const footballTag = {
  id: 't1',
  title: 'Football',
  category: { id: 'c1', name: 'Sports' },
}
const aiTag = {
  id: 't2',
  title: 'AI',
  category: { id: 'c2', name: 'Technology' },
}

describe('TagPills', () => {
  const selectTagMock = vi.fn()

  beforeEach(() => {
    selectTagMock.mockReset()
  })

  it('shows 4 skeleton placeholders while loading, instead of the pill row', () => {
    useTagPillsMock.mockReturnValue({
      tags: [],
      isLoading: true,
      selectedTagId: undefined,
      selectTag: selectTagMock,
    })

    render(<TagPills />)

    expect(screen.getAllByRole('status')).toHaveLength(4)
    expect(screen.queryByRole('radiogroup')).not.toBeInTheDocument()
  })

  it('renders nothing when loading has finished and there are no tags', () => {
    useTagPillsMock.mockReturnValue({
      tags: [],
      isLoading: false,
      selectedTagId: undefined,
      selectTag: selectTagMock,
    })

    const { container } = render(<TagPills />)

    expect(container).toBeEmptyDOMElement()
  })

  it('renders an "All" pill plus one pill per tag', () => {
    useTagPillsMock.mockReturnValue({
      tags: [footballTag, aiTag],
      isLoading: false,
      selectedTagId: undefined,
      selectTag: selectTagMock,
    })

    render(<TagPills />)

    expect(screen.getByRole('radio', { name: 'All' })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Football' })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'AI' })).toBeInTheDocument()
  })

  it('marks the selected tag as checked and "All" as unchecked', () => {
    useTagPillsMock.mockReturnValue({
      tags: [footballTag],
      isLoading: false,
      selectedTagId: 't1',
      selectTag: selectTagMock,
    })

    render(<TagPills />)

    expect(screen.getByRole('radio', { name: 'Football' })).toBeChecked()
    expect(screen.getByRole('radio', { name: 'All' })).not.toBeChecked()
  })

  it('marks "All" as checked when there is no selected tag', () => {
    useTagPillsMock.mockReturnValue({
      tags: [footballTag],
      isLoading: false,
      selectedTagId: undefined,
      selectTag: selectTagMock,
    })

    render(<TagPills />)

    expect(screen.getByRole('radio', { name: 'All' })).toBeChecked()
  })

  it('calls selectTag with the tag id when a tag pill is clicked', () => {
    useTagPillsMock.mockReturnValue({
      tags: [footballTag],
      isLoading: false,
      selectedTagId: undefined,
      selectTag: selectTagMock,
    })

    render(<TagPills />)
    fireEvent.click(screen.getByRole('radio', { name: 'Football' }))

    expect(selectTagMock).toHaveBeenCalledWith('t1')
  })

  it('calls selectTag with undefined when the "All" pill is clicked', () => {
    useTagPillsMock.mockReturnValue({
      tags: [footballTag],
      isLoading: false,
      selectedTagId: 't1',
      selectTag: selectTagMock,
    })

    render(<TagPills />)
    fireEvent.click(screen.getByRole('radio', { name: 'All' }))

    expect(selectTagMock).toHaveBeenCalledWith(undefined)
  })
})
