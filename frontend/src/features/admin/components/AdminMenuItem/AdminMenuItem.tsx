import { Link } from '@tanstack/react-router'

import { DropdownMenuItem } from '@/components/ui/dropdown-menu'
import { useCurrentUser } from '@/features/user/hooks/useCurrentUser'

export const AdminMenuItem = () => {
  const { user, isAuthenticated } = useCurrentUser()

  if (!isAuthenticated || !user?.is_superuser) return null

  return (
    <DropdownMenuItem render={<Link to="/admin/tags" />}>
      Admin interface
    </DropdownMenuItem>
  )
}
