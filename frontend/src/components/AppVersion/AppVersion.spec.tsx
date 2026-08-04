import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { AppVersion } from '.'

describe('AppVersion', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('renders the version stamped at build time', () => {
    vi.stubEnv('VITE_APP_VERSION', '1.4.2')

    render(<AppVersion />)

    expect(screen.getByText('v1.4.2')).toBeInTheDocument()
  })

  it('falls back to "dev" when no version was stamped', () => {
    vi.stubEnv('VITE_APP_VERSION', undefined)

    render(<AppVersion />)

    expect(screen.getByText('vdev')).toBeInTheDocument()
  })
})
