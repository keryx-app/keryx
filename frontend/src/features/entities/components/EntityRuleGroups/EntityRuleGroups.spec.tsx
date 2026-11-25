import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { EntityRule, EntityRuleOut } from '@/api/openapi'
import { groupEntityRules } from '@/features/entities/utils/entityRuleGroups'

import { EntityRuleGroups } from '.'

const rule = (id: string, name: string, r: EntityRule): EntityRuleOut => ({
  entity: { id, name },
  rule: r,
  updated_at: '2026-11-24T10:00:00Z',
})

const groups = groupEntityRules([
  rule('e-openai', 'OpenAI', 'follow'),
  rule('e-fifa', 'FIFA', 'less'),
  rule('e-nato', 'NATO', 'mute'),
])

const renderGroups = (
  props: Partial<Parameters<typeof EntityRuleGroups>[0]> = {},
) =>
  render(
    <EntityRuleGroups
      groups={groups}
      isLoading={false}
      isError={false}
      onRetry={vi.fn()}
      onRemove={vi.fn()}
      removingId={null}
      removeFailed={false}
      {...props}
    />,
  )

describe('EntityRuleGroups', () => {
  it('shows a loading message while the rules load', () => {
    renderGroups({ isLoading: true, groups: [] })
    expect(screen.getByText('Loading entities…')).toBeInTheDocument()
  })

  it('shows an error with a retry button when the rules fail to load', async () => {
    const onRetry = vi.fn()
    renderGroups({ isError: true, groups: [], onRetry })

    expect(screen.getByRole('alert')).toHaveTextContent(
      "Couldn't load your entities.",
    )
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalled()
  })

  it('explains how to follow entities when there are no rules', () => {
    renderGroups({ groups: [] })

    expect(
      screen.getByText(
        "You haven't followed, lowered or muted any entities yet.",
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Soon you'll be able to follow one/),
    ).toBeInTheDocument()
  })

  it('renders one titled section per group with its entities', () => {
    renderGroups()

    for (const [title, name] of [
      ['Following', 'OpenAI'],
      ['Less', 'FIFA'],
      ['Muted', 'NATO'],
    ]) {
      const section = screen.getByRole('region', { name: title })
      expect(within(section).getByRole('listitem')).toHaveTextContent(name)
    }
  })

  it('passes the entity id up when a row is removed', async () => {
    const onRemove = vi.fn()
    renderGroups({ onRemove })

    await userEvent.click(screen.getByRole('button', { name: 'Remove FIFA' }))
    expect(onRemove).toHaveBeenCalledWith('e-fifa')
  })

  it('disables every remove button while one removal runs', () => {
    renderGroups({ removingId: 'e-fifa' })

    expect(
      screen.getByRole('button', { name: 'Remove FIFA' }),
    ).toHaveTextContent('Removing…')
    for (const name of ['Remove OpenAI', 'Remove FIFA', 'Remove NATO']) {
      expect(screen.getByRole('button', { name })).toBeDisabled()
    }
  })

  it('says so when a removal fails', () => {
    renderGroups({ removeFailed: true })
    expect(screen.getByRole('alert')).toHaveTextContent(
      "Couldn't remove that entity. Try again.",
    )
  })
})
