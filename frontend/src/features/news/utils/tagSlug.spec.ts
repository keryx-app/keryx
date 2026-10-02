import { describe, expect, it } from 'vitest'

import { findTagBySlug, slugify } from './tagSlug'

describe('slugify', () => {
  it('lowercases a simple title', () => {
    expect(slugify('Football')).toBe('football')
  })

  it('replaces spaces with hyphens', () => {
    expect(slugify('Health and Medicine')).toBe('health-and-medicine')
  })

  it('collapses non-alphanumeric runs into a single hyphen', () => {
    expect(slugify('AI & Big Tech')).toBe('ai-big-tech')
  })

  it('trims leading and trailing hyphens', () => {
    expect(slugify('  Climate!  ')).toBe('climate')
  })
})

describe('findTagBySlug', () => {
  const footballTag = {
    id: 't1',
    title: 'Football',
    category: { id: 'c1', name: 'Sports' },
  }
  const healthTag = {
    id: 't2',
    title: 'Health and Medicine',
    category: { id: 'c2', name: 'Science' },
  }
  const tags = [footballTag, healthTag]

  it('returns the tag whose slugified title matches', () => {
    expect(findTagBySlug(tags, 'health-and-medicine')).toEqual(healthTag)
  })

  it('returns undefined when no tag matches', () => {
    expect(findTagBySlug(tags, 'nonexistent')).toBeUndefined()
  })

  it('returns undefined when slug is undefined', () => {
    expect(findTagBySlug(tags, undefined)).toBeUndefined()
  })
})
