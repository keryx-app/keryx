import { describe, expect, it } from 'vitest'

import { storyShareUrl } from './shareUrl'

describe('storyShareUrl', () => {
  it('points at the share page on the given origin', () => {
    expect(storyShareUrl('abc-123', 'https://keryx.example')).toBe(
      'https://keryx.example/s/abc-123',
    )
  })

  it('defaults to the current origin', () => {
    expect(storyShareUrl('abc-123')).toBe(`${window.location.origin}/s/abc-123`)
  })
})
