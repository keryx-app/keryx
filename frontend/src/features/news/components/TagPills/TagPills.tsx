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
      >
        <RadioGroupItem value="all" aria-label="All">
          All
        </RadioGroupItem>
        {tags.map((tag) => (
          <RadioGroupItem key={tag.id} value={tag.id} aria-label={tag.title}>
            {tag.title}
          </RadioGroupItem>
        ))}
      </RadioGroup>
    </div>
  )
}
