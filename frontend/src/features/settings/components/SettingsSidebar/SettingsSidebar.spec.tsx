import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { describe, expect, it, vi } from 'vitest'

import { SettingsSidebar } from '.'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({
      to,
      children,
      'aria-current': ariaCurrent,
    }: {
      to: string
      children?: ReactNode
      'aria-current'?: string
    }) => (
      <a href={to} aria-current={ariaCurrent}>
        {children}
      </a>
    ),
  }
})

describe('SettingsSidebar', () => {
  it('renders a Topics link', () => {
    render(<SettingsSidebar activeTab="topics" />)
    expect(screen.getByRole('link', { name: 'Topics' })).toBeInTheDocument()
  })

  it('marks Topics as the current page when it is the active tab', () => {
    render(<SettingsSidebar activeTab="topics" />)
    expect(screen.getByRole('link', { name: 'Topics' })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('renders a Regions link', () => {
    render(<SettingsSidebar activeTab="topics" />)
    expect(screen.getByRole('link', { name: 'Regions' })).toBeInTheDocument()
  })

  it('marks Regions as the current page when it is the active tab', () => {
    render(<SettingsSidebar activeTab="regions" />)
    expect(screen.getByRole('link', { name: 'Regions' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('link', { name: 'Topics' })).not.toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('renders a Newsletter link, current when its tab is active', () => {
    render(<SettingsSidebar activeTab="newsletter" />)

    expect(screen.getByRole('link', { name: 'Newsletter' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('link', { name: 'Topics' })).not.toHaveAttribute(
      'aria-current',
    )
  })

  it('renders an Entities link, current when its tab is active', () => {
    render(<SettingsSidebar activeTab="entities" />)

    expect(screen.getByRole('link', { name: 'Entities' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('link', { name: 'Regions' })).not.toHaveAttribute(
      'aria-current',
    )
  })

  it('renders a Feed link, current when its tab is active', () => {
    render(<SettingsSidebar activeTab="feed" />)

    expect(screen.getByRole('link', { name: 'Feed' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('link', { name: 'Entities' })).not.toHaveAttribute(
      'aria-current',
    )
  })

  it('lists the tabs in order', () => {
    render(<SettingsSidebar activeTab="topics" />)

    expect(screen.getAllByRole('link').map((link) => link.textContent)).toEqual(
      ['Topics', 'Regions', 'Entities', 'Feed', 'Newsletter'],
    )
  })
})
