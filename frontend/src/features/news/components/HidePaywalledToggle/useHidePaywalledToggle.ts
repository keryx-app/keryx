import { useNavigate, useSearch } from '@tanstack/react-router'

export const useHidePaywalledToggle = () => {
  const { hidePaywalled } = useSearch({ from: '/news' })
  const navigate = useNavigate({ from: '/news' })

  const toggle = (next: boolean) => {
    navigate({
      search: (prev) => ({
        ...prev,
        hidePaywalled: next || undefined,
      }),
    })
  }

  return {
    hidePaywalled: hidePaywalled ?? false,
    toggle,
  }
}
