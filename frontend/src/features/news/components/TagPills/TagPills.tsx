import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { Skeleton } from '@/components/ui/skeleton'

import { useTagPills } from './useTagPills'

export const TagPills = () => {
  const { tags, isLoading, selectedTagId, selectTag } = useTagPills()

  if (isLoading) {
    return (
      <div className="mb-4 flex gap-2 overflow-x-auto">
        <Skeleton className="h-8 w-24" />
        <Skeleton className="h-8 w-24" />
        <Skeleton className="h-8 w-24" />
        <Skeleton className="h-8 w-24" />
      </div>
    )
  }

  if (tags.length === 0) return null

  return (
    <div className="mb-4 overflow-x-auto">
      <RadioGroup
        aria-label="Filter news by topic"
        value={selectedTagId ?? 'all'}
        onValueChange={(value) =>
          selectTag(value === 'all' ? undefined : value)
        }
        className="flex flex-wrap gap-2 bg-transparent p-0"
      >
        <RadioGroupItem
          value="all"
          aria-label="All"
          className={PILL_CLASS_NAME}
        >
          All
        </RadioGroupItem>
        {tags.map((tag) => (
          <RadioGroupItem
            key={tag.id}
            value={tag.id}
            aria-label={tag.title}
            className={PILL_CLASS_NAME}
          >
            {tag.title}
          </RadioGroupItem>
        ))}
      </RadioGroup>
    </div>
  )
}

// Each pill looks like its own standalone button (visible border + background),
// not the fused/connected segmented-track look `RadioGroupItem` has elsewhere
// (e.g. TopicPreferencesFields) -- separated by the parent's `gap-2` instead of
// sharing one background strip. Selected state uses Keryx's brand gold
// (--color-gold, see styles.css), matching the same soft tint/border/text
// treatment the Briefing tab badge uses for gold accents.
const PILL_CLASS_NAME =
  'rounded-full border border-border bg-background px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted hover:text-foreground data-checked:border-gold data-checked:bg-gold/10 data-checked:text-gold data-checked:shadow-none'
