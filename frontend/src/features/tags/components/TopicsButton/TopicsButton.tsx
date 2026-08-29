import { Tags } from 'lucide-react'

import type { TagPreference } from '@/api/openapi'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'

import { useTopicsButton } from './useTopicsButton'
import { groupTagsByCategory } from './utils'

const PREFERENCE_OPTIONS: { value: TagPreference; label: string }[] = [
  { value: 'muted', label: 'Muted' },
  { value: 'normal', label: 'Normal' },
  { value: 'priority', label: 'Priority' },
]

export const TopicsButton = () => {
  const { open, setOpen, tags, isLoading, setPreference, save, isSaving } =
    useTopicsButton()

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" />}>
        <Tags />
        Topics
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Your topics</DialogTitle>
          <DialogDescription>
            Choose how each topic appears in your feed — muted topics are
            hidden, priority topics are highlighted.
          </DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <p className="text-sm text-muted-foreground">Loading topics…</p>
        ) : (
          <div className="flex max-h-[50vh] flex-col gap-4 overflow-y-auto pr-1">
            {groupTagsByCategory(tags).map((group) => (
              <div key={group.category.id}>
                <h3 className="mb-2 text-sm font-semibold">
                  {group.category.name}
                </h3>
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
                          setPreference(tag.id, value as TagPreference)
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
        )}

        <DialogFooter>
          <Button onClick={() => save()} disabled={isSaving}>
            {isSaving ? 'Saving…' : 'Save'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
