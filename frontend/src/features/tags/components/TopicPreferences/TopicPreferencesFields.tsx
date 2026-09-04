import type { TagPreference } from '@/api/openapi'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'

import type { TopicPreferenceTag } from './useTopicPreferences'
import { groupTagsByCategory } from './utils'

const PREFERENCE_OPTIONS: { value: TagPreference; label: string }[] = [
  { value: 'muted', label: 'Muted' },
  { value: 'normal', label: 'Normal' },
  { value: 'priority', label: 'Priority' },
]

export type TopicPreferencesFieldsProps = {
  tags: TopicPreferenceTag[]
  isLoading: boolean
  onPreferenceChange: (id: string, preference: TagPreference) => void
}

export const TopicPreferencesFields = ({
  tags,
  isLoading,
  onPreferenceChange,
}: TopicPreferencesFieldsProps) => {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading topics…</p>
  }

  return (
    <div className="flex max-h-[50vh] flex-col gap-4 overflow-y-auto pr-1">
      {groupTagsByCategory(tags).map((group) => (
        <div key={group.category.id}>
          <h3 className="mb-2 text-sm font-semibold">{group.category.name}</h3>
          <ul className="flex flex-col gap-3">
            {group.tags.map((tag) => (
              <li
                key={tag.id}
                className="flex items-center justify-between gap-4"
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
      ))}
    </div>
  )
}
