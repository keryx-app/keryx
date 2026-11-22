import { describe, expect, it } from 'vitest'

import { makeBriefing, makeBriefingItem } from '../testFixtures'
import { reconcileBriefing } from './reconcileBriefing'

const pending = (candidateId: string, position: number) =>
  makeBriefingItem({
    candidate_id: candidateId,
    tier: 'topics',
    position,
    headline: `Group title ${candidateId}`,
    summary: null,
    summary_pending: true,
  })

const filled = (candidateId: string, position: number) =>
  makeBriefingItem({
    candidate_id: candidateId,
    tier: 'topics',
    position,
    headline: `Headline ${candidateId}`,
    summary: `Summary ${candidateId}`,
    summary_pending: false,
  })

const opened = '2026-11-13T09:05:00Z'

describe('reconcileBriefing', () => {
  it('keeps what is shown when there is no briefing any more', () => {
    const displayed = makeBriefing()
    expect(reconcileBriefing(displayed, null)).toEqual({
      displayed,
      next: null,
    })
  })

  it('shows the latest briefing when nothing is shown yet', () => {
    const latest = makeBriefing()
    expect(reconcileBriefing(null, latest)).toEqual({
      displayed: latest,
      next: null,
    })
  })

  it('holds a different briefing as the next one and leaves the shown one alone', () => {
    const displayed = makeBriefing({ id: 'current', opened_at: opened })
    const latest = makeBriefing({ id: 'draft' })

    const result = reconcileBriefing(displayed, latest)

    expect(result.displayed).toBe(displayed)
    expect(result.next).toBe(latest)
  })

  it('replaces a briefing nobody has opened yet', () => {
    const displayed = makeBriefing({ items: [pending('a', 1)] })
    const latest = makeBriefing({ items: [filled('b', 1), filled('a', 2)] })

    expect(reconcileBriefing(displayed, latest)).toEqual({
      displayed: latest,
      next: null,
    })
  })

  it('fills in text for the opened briefing without moving anything', () => {
    const displayed = makeBriefing({
      opened_at: opened,
      new_count: 0,
      remaining_count: 10,
      items: [pending('a', 1), pending('b', 2), pending('c', 3)],
    })
    // The latest response lists items in another order and is missing "c".
    const latest = makeBriefing({
      opened_at: opened,
      new_count: 2,
      remaining_count: 12,
      items: [filled('b', 1), filled('a', 2)],
    })

    const { displayed: merged, next } = reconcileBriefing(displayed, latest)

    expect(next).toBeNull()
    expect(merged?.items.map((item) => item.candidate_id)).toEqual([
      'a',
      'b',
      'c',
    ])
    expect(merged?.items.map((item) => item.position)).toEqual([1, 2, 3])
    expect(merged?.items[0]).toMatchObject({
      headline: 'Headline a',
      summary: 'Summary a',
      summary_pending: false,
    })
    expect(merged?.items[2]).toEqual(displayed.items[2])
    expect(merged?.new_count).toBe(2)
    expect(merged?.remaining_count).toBe(12)
  })

  it('clears a held next briefing once the server serves the shown one again', () => {
    const displayed = makeBriefing({ opened_at: opened })
    expect(
      reconcileBriefing(displayed, makeBriefing({ opened_at: opened })).next,
    ).toBeNull()
  })
})
