import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useTheme } from '@/hooks/useTheme'

import { ThemeProvider } from '.'

const ThemeConsumer = () => {
  const { theme, toggleTheme } = useTheme()
  return <button onClick={toggleTheme}>Theme: {theme}</button>
}

describe('ThemeProvider', () => {
  beforeEach(() => {
    localStorage.clear()
    document.documentElement.classList.remove('dark')
  })

  it('renders its children', () => {
    render(
      <ThemeProvider>
        <span>Child content</span>
      </ThemeProvider>,
    )

    expect(screen.getByText('Child content')).toBeInTheDocument()
  })

  it('defaults to light when there is no stored preference and no system preference', () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>,
    )

    expect(screen.getByText('Theme: light')).toBeInTheDocument()
    expect(document.documentElement).not.toHaveClass('dark')
  })

  it('uses the stored theme over the system preference', () => {
    localStorage.setItem('theme', 'dark')

    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>,
    )

    expect(screen.getByText('Theme: dark')).toBeInTheDocument()
    expect(document.documentElement).toHaveClass('dark')
  })

  it('toggles the theme, updates the html class, and persists the choice', async () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Theme: light' }))

    expect(screen.getByText('Theme: dark')).toBeInTheDocument()
    expect(document.documentElement).toHaveClass('dark')
    expect(localStorage.getItem('theme')).toBe('dark')
  })

  it('respects the system preference when nothing is stored', () => {
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: true,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))

    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>,
    )

    expect(screen.getByText('Theme: dark')).toBeInTheDocument()
  })
})
