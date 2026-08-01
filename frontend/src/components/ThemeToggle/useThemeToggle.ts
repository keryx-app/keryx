import { useTheme } from '@/hooks/useTheme'

export const useThemeToggle = () => {
  const { theme, toggleTheme } = useTheme()

  return { isDark: theme === 'dark', toggleTheme }
}
