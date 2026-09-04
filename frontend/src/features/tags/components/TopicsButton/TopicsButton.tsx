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
import { TopicPreferencesFields } from '@/features/tags/components/TopicPreferences'

import { useTopicsButton } from './useTopicsButton'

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

        <TopicPreferencesFields
          tags={tags}
          isLoading={isLoading}
          onPreferenceChange={setPreference}
        />

        <DialogFooter>
          <Button onClick={() => save()} disabled={isSaving}>
            {isSaving ? 'Saving…' : 'Save'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
