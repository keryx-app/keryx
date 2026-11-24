import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { EntityRuleOut } from '@/api/openapi'

import { EntityRuleRow } from '.'

const nato: EntityRuleOut = {
  entity: { id: 'e-nato', name: 'NATO' },
  rule: 'follow',
  updated_at: '2026-11-24T10:00:00Z',
}

const renderRow = (props: Partial<Parameters<typeof EntityRuleRow>[0]> = {}) =>
  render(
    <ul>
      <EntityRuleRow
        rule={nato}
        isRemoving={false}
        disabled={false}
        onRemove={vi.fn()}
        {...props}
      />
    </ul>,
  )

describe('EntityRuleRow', () => {
  it('shows the entity name', () => {
    renderRow()
    expect(screen.getByRole('listitem')).toHaveTextContent('NATO')
  })

  it('removes the entity by id when its remove button is clicked', async () => {
    const onRemove = vi.fn()
    renderRow({ onRemove })

    await userEvent.click(screen.getByRole('button', { name: 'Remove NATO' }))

    expect(onRemove).toHaveBeenCalledWith('e-nato')
  })

  it('shows progress and disables the button while removing', () => {
    renderRow({ isRemoving: true })

    const button = screen.getByRole('button', { name: 'Remove NATO' })
    expect(button).toBeDisabled()
    expect(button).toHaveTextContent('Removing…')
  })

  it('disables the button while another removal runs', () => {
    renderRow({ disabled: true })
    expect(screen.getByRole('button', { name: 'Remove NATO' })).toBeDisabled()
  })
})
