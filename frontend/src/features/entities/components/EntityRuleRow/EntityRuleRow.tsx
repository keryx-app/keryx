import { XIcon } from 'lucide-react'

import type { EntityRuleOut } from '@/api/openapi'
import { Button } from '@/components/ui/button'

export type EntityRuleRowProps = {
  rule: EntityRuleOut
  isRemoving: boolean
  /** True while another row's removal runs. */
  disabled: boolean
  onRemove: (entityId: string) => void
}

export const EntityRuleRow = ({
  rule,
  isRemoving,
  disabled,
  onRemove,
}: EntityRuleRowProps) => (
  <li className="flex items-center justify-between gap-4 py-2">
    <span className="min-w-0 truncate text-sm font-medium">
      {rule.entity.name}
    </span>
    <Button
      variant="ghost"
      size="sm"
      aria-label={`Remove ${rule.entity.name}`}
      disabled={isRemoving || disabled}
      onClick={() => onRemove(rule.entity.id)}
    >
      <XIcon className="size-4" />
      {isRemoving ? 'Removing…' : 'Remove'}
    </Button>
  </li>
)
