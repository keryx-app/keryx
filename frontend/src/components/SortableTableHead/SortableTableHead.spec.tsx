import type { ReactNode } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { SortableTableHead } from '.'

const renderInTable = (ui: ReactNode) =>
  render(
    <table>
      <thead>
        <tr>{ui}</tr>
      </thead>
    </table>,
  )

describe('SortableTableHead', () => {
  it('renders its label as the button text', () => {
    renderInTable(
      <SortableTableHead direction={null} onSort={vi.fn()}>
        Count
      </SortableTableHead>,
    )

    expect(screen.getByRole('button', { name: 'Count' })).toBeInTheDocument()
  })

  it('marks the header as unsorted when direction is null', () => {
    renderInTable(
      <SortableTableHead direction={null} onSort={vi.fn()}>
        Count
      </SortableTableHead>,
    )

    expect(screen.getByRole('columnheader')).toHaveAttribute(
      'aria-sort',
      'none',
    )
  })

  it('marks the header as ascending when direction is asc', () => {
    renderInTable(
      <SortableTableHead direction="asc" onSort={vi.fn()}>
        Count
      </SortableTableHead>,
    )

    expect(screen.getByRole('columnheader')).toHaveAttribute(
      'aria-sort',
      'ascending',
    )
  })

  it('marks the header as descending when direction is desc', () => {
    renderInTable(
      <SortableTableHead direction="desc" onSort={vi.fn()}>
        Count
      </SortableTableHead>,
    )

    expect(screen.getByRole('columnheader')).toHaveAttribute(
      'aria-sort',
      'descending',
    )
  })

  it('calls onSort when the header button is clicked', () => {
    const onSort = vi.fn()
    renderInTable(
      <SortableTableHead direction={null} onSort={onSort}>
        Count
      </SortableTableHead>,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Count' }))

    expect(onSort).toHaveBeenCalledTimes(1)
  })
})
