import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { StoryTldr } from '.'

const TEXT =
  'Lisbon metro and bus workers began striking over pay on 3 December. The unions have called an open-ended strike.'

describe('StoryTldr', () => {
  it('shows the TLDR as a labelled region', () => {
    render(<StoryTldr text={TEXT} />)

    const region = screen.getByRole('region', { name: 'TLDR' })
    expect(region).toHaveTextContent('TLDR')
    expect(region).toHaveTextContent(TEXT)
  })

  it('uses the larger page text by default', () => {
    render(<StoryTldr text={TEXT} />)

    expect(screen.getByText(TEXT)).toHaveClass('text-base')
  })

  it('uses smaller text in a card', () => {
    render(<StoryTldr text={TEXT} size="card" />)

    expect(screen.getByText(TEXT)).toHaveClass('text-[15px]')
  })

  it('takes extra classes for spacing', () => {
    render(<StoryTldr text={TEXT} className="mt-6" />)

    expect(screen.getByRole('region', { name: 'TLDR' })).toHaveClass('mt-6')
  })
})
