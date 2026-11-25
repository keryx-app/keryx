import { StarIcon } from 'lucide-react'

import type { EntityRule, NewsEntryEntityOut } from '@/api/openapi'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'

import { useEntityChip } from './useEntityChip'

export type EntityChipProps = {
  entity: NewsEntryEntityOut
}

// A small outlined pill, matching TagPills' look at a smaller size.
// max-w-full plus the truncating name keeps a long entity name inside the
// row at 375 px instead of pushing the page sideways.
const CHIP_CLASS_NAME =
  'inline-flex max-w-full items-center gap-1 rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground hover:bg-muted hover:text-foreground'

// Read out after the name, since the star, dimming and strike-through are
// visual only.
const RULE_LABELS = {
  follow: 'following',
  less: 'less',
  mute: 'muted',
} as const satisfies Record<EntityRule, string>

const RULE_OPTIONS: Array<{ rule: EntityRule; label: string }> = [
  { rule: 'follow', label: 'Follow' },
  { rule: 'less', label: 'Less' },
  { rule: 'mute', label: 'Mute' },
]

export const EntityChip = ({ entity }: EntityChipProps) => {
  const { rule, choose, removeRule } = useEntityChip({ entity })

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={
          rule ? `${entity.name} (${RULE_LABELS[rule]})` : entity.name
        }
        data-rule={rule ?? undefined}
        className={cn(
          CHIP_CLASS_NAME,
          rule === 'follow' && 'border-gold text-gold',
          rule === 'less' && 'opacity-60',
          rule === 'mute' && 'line-through opacity-60',
        )}
      >
        {rule === 'follow' && (
          <StarIcon
            aria-hidden="true"
            className="size-3 shrink-0 fill-current"
          />
        )}
        <span className="truncate">{entity.name}</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-auto">
        <DropdownMenuRadioGroup
          value={rule ?? ''}
          aria-label={`Rule for ${entity.name}`}
        >
          {RULE_OPTIONS.map((option) => (
            <DropdownMenuRadioItem
              key={option.rule}
              value={option.rule}
              closeOnClick
              onClick={() => choose(option.rule)}
            >
              {option.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        {rule && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={removeRule}>
              Remove rule
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
