import { SlidersHorizontal } from 'lucide-react'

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

import { useNewsSourceButton } from './useNewsSourceButton'

export const NewsSourceButton = () => {
  const {
    open,
    setOpen,
    sources,
    isLoading,
    selectedIds,
    toggleSource,
    save,
    isSaving,
  } = useNewsSourceButton()

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" />}>
        <SlidersHorizontal />
        Sources
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Your sources</DialogTitle>
          <DialogDescription>
            Toggle a source to add or remove it from your feed.{' '}
            {selectedIds.size} selected.
          </DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <p className="text-sm text-muted-foreground">Loading sources…</p>
        ) : (
          <ul className="flex max-h-[50vh] flex-col gap-3 overflow-y-auto pr-1">
            {sources.map((source) => (
              <li
                key={source.id}
                className="flex items-center justify-between gap-4"
              >
                <span className="text-sm font-medium">{source.name}</span>
                <Switch
                  aria-label={source.name}
                  checked={selectedIds.has(source.id)}
                  onCheckedChange={() => toggleSource(source.id)}
                />
              </li>
            ))}
          </ul>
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
