import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

import '@testing-library/jest-dom/vitest'

beforeEach(() => {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }))
})

afterEach(() => {
  cleanup()
})
