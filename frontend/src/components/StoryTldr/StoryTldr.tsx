import { cn } from '@/lib/utils'

export type StoryTldrProps = {
  /** The story overview's 2-3 sentences on where the story stands. */
  text: string
  /** `page` sits under a story page's header; `card` sits in a Top stories
   * card. */
  size?: 'page' | 'card'
  className?: string
}

/** A story's TLDR (KER-285): a grey box labelled "TLDR" with where a story
 * of three or more updates stands. Shared by the story page and Top
 * stories, so it takes the text, not a feature's API type. */
export const StoryTldr = ({
  text,
  size = 'page',
  className,
}: StoryTldrProps) => (
  <section
    aria-label="TLDR"
    className={cn(
      'rounded-lg bg-muted',
      size === 'page' ? 'px-5 pt-4.5 pb-5' : 'px-3.5 py-3',
      className,
    )}
  >
    <p
      className={cn(
        'font-semibold tracking-wider text-muted-foreground uppercase',
        size === 'page' ? 'text-xs' : 'text-[11px]',
      )}
    >
      TLDR
    </p>
    <p
      className={cn(
        'text-foreground',
        size === 'page'
          ? 'mt-2 text-base leading-relaxed'
          : 'mt-1.5 text-[15px] leading-normal',
      )}
    >
      {text}
    </p>
  </section>
)
