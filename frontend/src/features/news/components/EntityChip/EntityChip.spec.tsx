import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { EntityRule } from '@/api/openapi'

import { EntityChip } from '.'
import { useEntityChip } from './useEntityChip'

vi.mock('./useEntityChip', () => ({ useEntityChip: vi.fn() }))

const useEntityChipMock = vi.mocked(useEntityChip)
const choose = vi.fn()
const removeRule = vi.fn()

const renderChip = (rule: EntityRule | null) => {
  useEntityChipMock.mockReturnValue({ rule, choose, removeRule })
  render(<EntityChip entity={{ id: 'e-ada', name: 'Ada Lovelace', rule }} />)
}

// Base UI opens the menu on a requestAnimationFrame-deferred handler, so
// wait for aria-expanded before querying the popup (see UserMenu.spec.tsx).
const openMenu = async (name: string) => {
  const trigger = screen.getByRole('button', { name })
  await userEvent.click(trigger)
  await waitFor(() => expect(trigger).toHaveAttribute('aria-expanded', 'true'))
  return trigger
}

describe('EntityChip', () => {
  beforeEach(() => {
    choose.mockReset()
    removeRule.mockReset()
  })

  it('shows the entity name with no rule marker', () => {
    renderChip(null)

    const chip = screen.getByRole('button', { name: 'Ada Lovelace' })
    expect(chip).toHaveTextContent('Ada Lovelace')
    expect(chip).not.toHaveAttribute('data-rule')
    expect(chip.querySelector('svg')).toBeNull()
  })

  it.each([
    ['follow', 'Ada Lovelace (following)', 'text-gold'],
    ['less', 'Ada Lovelace (less)', 'opacity-60'],
    ['mute', 'Ada Lovelace (muted)', 'line-through'],
  ] as const)('marks a %s rule', (rule, name, className) => {
    renderChip(rule)

    const chip = screen.getByRole('button', { name })
    expect(chip).toHaveAttribute('data-rule', rule)
    expect(chip).toHaveClass(className)
  })

  it('shows a star on a followed chip', () => {
    renderChip('follow')

    const chip = screen.getByRole('button', {
      name: 'Ada Lovelace (following)',
    })
    expect(chip.querySelector('svg')).not.toBeNull()
  })

  it('offers Follow, Less and Mute, and no Remove rule without a rule', async () => {
    renderChip(null)

    await openMenu('Ada Lovelace')

    for (const option of ['Follow', 'Less', 'Mute']) {
      expect(
        screen.getByRole('menuitemradio', { name: option }),
      ).toHaveAttribute('aria-checked', 'false')
    }
    expect(screen.queryByRole('menuitem', { name: 'Remove rule' })).toBeNull()
  })

  it('names the rule menu after the entity', async () => {
    renderChip(null)

    await openMenu('Ada Lovelace')

    expect(
      screen.getByRole('group', { name: 'Rule for Ada Lovelace' }),
    ).toBeInTheDocument()
  })

  it('saves the chosen rule and closes the menu', async () => {
    renderChip(null)
    const trigger = await openMenu('Ada Lovelace')

    await userEvent.click(screen.getByRole('menuitemradio', { name: 'Follow' }))

    expect(choose).toHaveBeenCalledWith('follow')
    await waitFor(() =>
      expect(trigger).toHaveAttribute('aria-expanded', 'false'),
    )
  })

  it('checks the current rule and offers Remove rule', async () => {
    renderChip('less')
    await openMenu('Ada Lovelace (less)')

    expect(screen.getByRole('menuitemradio', { name: 'Less' })).toHaveAttribute(
      'aria-checked',
      'true',
    )
    await userEvent.click(screen.getByRole('menuitem', { name: 'Remove rule' }))

    expect(removeRule).toHaveBeenCalled()
  })
})
