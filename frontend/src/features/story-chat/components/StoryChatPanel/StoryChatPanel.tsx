import type { ReactNode } from 'react'
import { X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'

import { StoryChatMessage } from '../StoryChatMessage'
import { StoryChatStarters } from '../StoryChatStarters'
import { useStoryChatPanel } from './useStoryChatPanel'

export type StoryChatPanelProps = {
  storyId: string
  open: boolean
  onClose: () => void
}

const TITLE = 'Ask about this story'

/**
 * Story chat (KER-308): docked to the right of the story on desktop, a
 * bottom sheet on phones. Stays mounted while closed, so the conversation
 * survives closing and reopening the panel on the same story.
 */
export const StoryChatPanel = ({
  storyId,
  open,
  onClose,
}: StoryChatPanelProps) => {
  const panel = useStoryChatPanel({ storyId })

  if (!open) return null

  if (panel.isDesktop) {
    return (
      <aside
        aria-labelledby="story-chat-title"
        className="sticky top-0 flex h-dvh w-[400px] flex-none flex-col border-l border-border bg-muted/40 xl:w-[420px]"
      >
        <ChatBody
          panel={panel}
          onClose={onClose}
          title={
            <h2 id="story-chat-title" className="font-semibold">
              {TITLE}
            </h2>
          }
        />
      </aside>
    )
  }

  return (
    <Sheet open onOpenChange={(next) => !next && onClose()}>
      <SheetContent
        side="bottom"
        showCloseButton={false}
        // Same data-[side=bottom] variant as the sheet's own h-auto, so
        // tailwind-merge replaces it: a plain h-[85dvh] loses to it, the sheet
        // grows with the conversation and the log never scrolls (KER-309).
        className="gap-0 rounded-t-2xl bg-muted/40 p-0 data-[side=bottom]:h-[85dvh]"
      >
        <ChatBody
          panel={panel}
          onClose={onClose}
          title={<SheetTitle className="font-semibold">{TITLE}</SheetTitle>}
        />
      </SheetContent>
    </Sheet>
  )
}

type Panel = ReturnType<typeof useStoryChatPanel>

const ChatBody = ({
  panel,
  onClose,
  title,
}: {
  panel: Panel
  onClose: () => void
  title: ReactNode
}) => (
  <>
    <header className="flex h-14 flex-none items-center justify-between border-b border-border bg-background px-4">
      {title}
      <div className="flex items-center gap-1">
        {!panel.isEmpty && (
          <Button
            variant="ghost"
            size="sm"
            onClick={panel.startNewChat}
            disabled={panel.isStreaming}
          >
            New chat
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onClose}
          aria-label="Close chat"
        >
          <X aria-hidden="true" />
        </Button>
      </div>
    </header>

    <div
      ref={panel.logRef}
      role="log"
      aria-label="Conversation"
      className="flex flex-1 flex-col gap-4 overflow-y-auto p-4"
    >
      {panel.isEmpty && <StoryChatStarters onPick={panel.ask} />}
      {panel.messages.map((message) => (
        <StoryChatMessage
          key={message.id}
          message={message}
          streaming={message.id === panel.streamingId}
        />
      ))}
      <StatusNotice panel={panel} />
    </div>

    <form
      onSubmit={panel.submit}
      className="flex flex-none flex-col gap-2 border-t border-border bg-background px-4 pt-3.5 pb-4"
    >
      <div className="flex gap-2">
        <label htmlFor="story-chat-question" className="sr-only">
          Your question
        </label>
        <Input
          id="story-chat-question"
          value={panel.draft}
          onChange={(event) => panel.setDraft(event.target.value)}
          placeholder={
            panel.isEmpty ? 'Ask about this story…' : 'Ask a follow-up…'
          }
          disabled={panel.isInputDisabled}
          autoComplete="off"
          maxLength={1000}
          className="h-11 text-base"
        />
        <Button type="submit" className="h-11" disabled={!panel.canSend}>
          Send
        </Button>
      </div>
      <div className="flex justify-between gap-3 text-xs text-muted-foreground">
        <span>
          {panel.isEmpty
            ? "Answers come from Keryx's coverage of this story; background is marked."
            : "From Keryx's coverage · background is marked"}
        </span>
        {panel.remainingToday !== null && (
          <span className="flex-none">{panel.remainingToday} left today</span>
        )}
      </div>
    </form>
  </>
)

const Notice = ({
  title,
  children,
}: {
  title: string
  children?: ReactNode
}) => (
  <div
    role="status"
    className="flex flex-col items-start gap-2 rounded-xl border border-border bg-background px-4 py-3 text-sm"
  >
    <p className="font-semibold">{title}</p>
    {children}
  </div>
)

const StatusNotice = ({ panel }: { panel: Panel }) => {
  switch (panel.status.kind) {
    case 'cutOff':
      return (
        <Notice title="Answer cut off">
          <Button variant="outline" size="sm" onClick={panel.retry}>
            Retry
          </Button>
        </Notice>
      )
    case 'unavailable':
      return (
        <Notice title="Couldn't answer just now">
          <Button variant="outline" size="sm" onClick={panel.retry}>
            Retry
          </Button>
        </Notice>
      )
    case 'limitReached':
      return (
        <Notice title="You've used today's questions">
          <p className="text-muted-foreground">
            {panel.resetsAt
              ? `You can ask again from ${panel.resetsAt}. `
              : 'You can ask again tomorrow. '}
            The story's updates and sources stay open as usual.
          </p>
        </Notice>
      )
    case 'tooLong':
      return (
        <Notice title="This chat is full">
          <p className="text-muted-foreground">
            Start a new chat to keep asking about this story.
          </p>
          <Button variant="outline" size="sm" onClick={panel.startNewChat}>
            New chat
          </Button>
        </Notice>
      )
    case 'notFound':
      return (
        <Notice title="This story is no longer available">
          <p className="text-muted-foreground">
            It may have been merged into a bigger story.
          </p>
        </Notice>
      )
    default:
      return null
  }
}
