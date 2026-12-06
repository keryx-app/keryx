import { Check, Share } from 'lucide-react'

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
  /** What's being shared, passed to the share sheet. */
  title: string
  /** `icon`: an icon button (lists); `labelled`: an outline "Share" button
   * (page headers). */
  variant?: 'icon' | 'labelled'
  /** The button's accessible name, e.g. "Share story". */
  label?: string
}

/** Shares a link: the device's share sheet where the browser has one
 * (most phones), else a popover with the link and Copy link.
 * Presentational: the caller builds the link. */
export const ShareButton = ({
  url,
  title,
  variant = 'icon',
  label = 'Share',
}: ShareButtonProps) => {
  const { open, onOpenChange, copy, copied, copyFailed } = useShareButton({
    url,
    title,
  })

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
      </PopoverContent>
    </Popover>
  )
}
