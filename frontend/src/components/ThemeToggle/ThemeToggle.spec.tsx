import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useTheme } from '@/hooks/useTheme'

import { ThemeToggle } from '.'

vi.mock('@/hooks/useTheme', () => ({
  useTheme: vi.fn(),
}))

const useThemeMock = vi.mocked(useTheme)

describe('ThemeToggle', () => {
  beforeEach(() => {
    useThemeMock.mockReset()
  })

  it('shows a moon and a switch-to-dark-mode label when the theme is light', () => {
    useThemeMock.mockReturnValue({ theme: 'light', toggleTheme: vi.fn() })

    render(<ThemeToggle />)

    expect(
      screen.getByRole('button', { name: 'Switch to dark mode' }),
    ).toBeInTheDocument()
  })

  it('shows a sun and a switch-to-light-mode label when the theme is dark', () => {
    useThemeMock.mockReturnValue({ theme: 'dark', toggleTheme: vi.fn() })

    render(<ThemeToggle />)

    expect(
      screen.getByRole('button', { name: 'Switch to light mode' }),
    ).toBeInTheDocument()
  })

  it('calls toggleTheme when clicked', async () => {
    const toggleTheme = vi.fn()
    useThemeMock.mockReturnValue({ theme: 'light', toggleTheme })

    render(<ThemeToggle />)
    await userEvent.click(
      screen.getByRole('button', { name: 'Switch to dark mode' }),
    )

    expect(toggleTheme).toHaveBeenCalled()
  })
})
