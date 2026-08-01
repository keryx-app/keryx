import type { ReactNode } from 'react'

import { ThemeContext } from '@/lib/theme-context'

import { useThemeProvider } from './useThemeProvider'

export type ThemeProviderProps = {
  children?: ReactNode
}

export const ThemeProvider = ({ children }: ThemeProviderProps) => {
  const { theme, toggleTheme } = useThemeProvider()

  return (
    <ThemeContext.Provider value={{ theme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  )
}
