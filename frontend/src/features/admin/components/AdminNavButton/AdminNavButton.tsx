import { Link } from '@tanstack/react-router'

import { Button } from '@/components/ui/button'
import { useCurrentUser } from '@/features/user/hooks/useCurrentUser'

export const AdminNavButton = () => {
  const { user, isAuthenticated } = useCurrentUser()

  if (!isAuthenticated || !user?.is_superuser) return null

  return (
    <Button
      variant="outline"
      size="sm"
      nativeButton={false}
      render={<Link to="/admin/tags" />}
    >
      Admin interface
    </Button>
  )
}
