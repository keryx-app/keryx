import { Moon, Sun } from 'lucide-react'

import { Button } from '@/components/ui/button'

import { useThemeToggle } from './useThemeToggle'

export const ThemeToggle = () => {
  const { isDark, toggleTheme } = useThemeToggle()

  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      onClick={toggleTheme}
    >
      {isDark ? <Sun /> : <Moon />}
    </Button>
  )
}
