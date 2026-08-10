import { Tags } from 'lucide-react'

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
import { Switch } from '@/components/ui/switch'

import { useTopicsButton } from './useTopicsButton'
import { groupTagsByCategory } from './utils'

export const TopicsButton = () => {
  const {
    open,
    setOpen,
    tags,
    isLoading,
    selectedIds,
    toggleTag,
    save,
    isSaving,
  } = useTopicsButton()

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
            Toggle a topic to add or remove it from your interests.{' '}
            {selectedIds.size} selected.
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
                      <Switch
                        aria-label={tag.title}
                        checked={selectedIds.has(tag.id)}
                        onCheckedChange={() => toggleTag(tag.id)}
                      />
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
