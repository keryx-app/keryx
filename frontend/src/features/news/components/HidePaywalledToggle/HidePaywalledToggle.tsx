import { BrickWallIcon } from 'lucide-react'

import { buttonVariants } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { cn } from '@/lib/utils'

import { useHidePaywalledToggle } from './useHidePaywalledToggle'

export const HidePaywalledToggle = () => {
  const { hidePaywalled, toggle } = useHidePaywalledToggle()

  return (
    <label
      className={cn(buttonVariants({ variant: 'outline' }), 'cursor-pointer')}
    >
      <BrickWallIcon aria-hidden="true" />
      Hide paywalled
      <Switch checked={hidePaywalled} onCheckedChange={toggle} />
    </label>
  )
}
