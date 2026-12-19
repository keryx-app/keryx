import type { TagPreference } from '@/api/openapi'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { groupTagsByCategory } from '@/features/tags/components/TopicPreferences'
import type {
  TagGroup,
  TopicPreferenceTag,
} from '@/features/tags/components/TopicPreferences'

const PREFERENCE_OPTIONS: { value: TagPreference; label: string }[] = [
  { value: 'muted', label: 'Muted' },
  { value: 'normal', label: 'Normal' },
  { value: 'priority', label: 'Priority' },
]

const describeCategoryStatus = (tags: TopicPreferenceTag[]): string => {
  const priorityCount = tags.filter((t) => t.preference === 'priority').length
  const mutedCount = tags.filter((t) => t.preference === 'muted').length

  if (priorityCount === 0 && mutedCount === 0) return 'All normal'

  const parts: string[] = []
  if (priorityCount > 0) parts.push(`${priorityCount} priority`)
  if (mutedCount > 0) parts.push(`${mutedCount} muted`)
  return parts.join(', ')
}

type CategoryCardProps = {
  group: TagGroup
  onPreferenceChange: (id: string, preference: TagPreference) => void
}

const CategoryCard = ({ group, onPreferenceChange }: CategoryCardProps) => (
  <div className="rounded-lg border border-border bg-card p-4">
    <div className="mb-3 flex items-center justify-between gap-4">
      <h3 className="font-semibold">{group.category.name}</h3>
      <span className="text-xs text-muted-foreground">
        {describeCategoryStatus(group.tags)}
      </span>
    </div>
    <ul className="flex flex-col gap-3">
      {group.tags.map((tag) => (
        <li
          key={tag.id}
          className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2"
        >
          <span className="text-sm font-medium">{tag.title}</span>
          <RadioGroup
            aria-label={tag.title}
            value={tag.preference}
            onValueChange={(value) =>
              onPreferenceChange(tag.id, value as TagPreference)
            }
          >
            {PREFERENCE_OPTIONS.map((option) => (
              <RadioGroupItem
                key={option.value}
                value={option.value}
                aria-label={`${tag.title}: ${option.label}`}
              >
                {option.label}
              </RadioGroupItem>
            ))}
          </RadioGroup>
        </li>
      ))}
    </ul>
  </div>
)

export type TopicPreferenceGroupsProps = {
  tags: TopicPreferenceTag[]
  isLoading: boolean
  onPreferenceChange: (id: string, preference: TagPreference) => void
}

export const TopicPreferenceGroups = ({
  tags,
  isLoading,
  onPreferenceChange,
}: TopicPreferenceGroupsProps) => {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading topics…</p>
  }

  const groups = groupTagsByCategory(tags)
  const leftColumn = groups.filter((_, index) => index % 2 === 0)
  const rightColumn = groups.filter((_, index) => index % 2 === 1)

  return (
    <div className="flex flex-col gap-4 lg:flex-row">
      <div className="flex flex-1 flex-col gap-4">
        {leftColumn.map((group) => (
          <CategoryCard
            key={group.category.id}
            group={group}
            onPreferenceChange={onPreferenceChange}
          />
        ))}
      </div>
      <div className="flex flex-1 flex-col gap-4">
        {rightColumn.map((group) => (
          <CategoryCard
            key={group.category.id}
            group={group}
            onPreferenceChange={onPreferenceChange}
          />
        ))}
      </div>
    </div>
  )
}
