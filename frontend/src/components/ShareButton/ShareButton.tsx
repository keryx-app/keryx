import { Check, Mail, MessageCircle, Send, Share } from 'lucide-react'

import { Button, buttonVariants } from '@/components/ui/button'
import {
  Popover,
  PopoverContent,
  PopoverTitle,
  PopoverTrigger,
} from '@/components/ui/popover'
import { cn } from '@/lib/utils'

import { useShareButton } from './useShareButton'

export type ShareButtonProps = {
  /** The link to share. */
  url: string
  /** What's being shared, passed to the share sheet and the share links. */
  title: string
  /** `icon`: an icon button (lists); `labelled`: an outline "Share" button
   * (page headers). */
  variant?: 'icon' | 'labelled'
  /** The button's accessible name, e.g. "Share story". */
  label?: string
}

const OPTION =
  'flex min-h-10 items-center gap-2.5 rounded-md px-2 text-sm text-foreground hover:bg-muted'

/** Shares a link: the device's share sheet where the browser has one
 * (most phones), else a popover with Copy link, WhatsApp, Telegram and
 * Email. Presentational: the caller builds the link. */
export const ShareButton = ({
  url,
  title,
  variant = 'icon',
  label = 'Share',
}: ShareButtonProps) => {
  const { open, onOpenChange, copy, copied, copyFailed, links } =
    useShareButton({ url, title })

  return (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger
        aria-label={label}
        className={cn(
          variant === 'icon'
            ? buttonVariants({ variant: 'ghost', size: 'icon-xs' })
            : buttonVariants({ variant: 'outline', size: 'sm' }),
        )}
      >
        <Share aria-hidden="true" className="size-4" />
        {variant === 'labelled' && <span>Share</span>}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 gap-3">
        <PopoverTitle>Share</PopoverTitle>
        <div className="flex items-center gap-2 rounded-md border border-border bg-muted/50 py-1 pr-1 pl-2.5">
          <input
            readOnly
            value={url}
            aria-label="Link"
            onFocus={(event) => event.currentTarget.select()}
            className="min-w-0 flex-1 truncate bg-transparent text-sm text-foreground/80 outline-none"
          />
          <Button type="button" size="sm" onClick={copy}>
            {copied && <Check aria-hidden="true" />}
            {copied ? 'Copied' : 'Copy link'}
          </Button>
        </div>
        {copyFailed && (
          <p role="alert" className="text-xs text-destructive">
            Couldn't copy. Select the link and copy it.
          </p>
        )}
        <div className="flex flex-col">
          <a
            href={links.whatsapp}
            target="_blank"
            rel="noreferrer"
            className={OPTION}
          >
            <MessageCircle aria-hidden="true" className="size-4" />
            WhatsApp
          </a>
          <a
            href={links.telegram}
            target="_blank"
            rel="noreferrer"
            className={OPTION}
          >
            <Send aria-hidden="true" className="size-4" />
            Telegram
          </a>
          <a href={links.email} className={OPTION}>
            <Mail aria-hidden="true" className="size-4" />
            Email
          </a>
        </div>
        <p className="border-t border-border pt-3 text-xs leading-relaxed text-muted-foreground">
          For Signal and other apps, copy the link and paste it. The preview
          appears on its own.
        </p>
      </PopoverContent>
    </Popover>
  )
}
