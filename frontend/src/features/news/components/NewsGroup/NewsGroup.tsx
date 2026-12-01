import { ChevronDownIcon } from 'lucide-react'

import type { NewsGroupOut, ReaderEventSource } from '@/api/openapi'
import { BreakingBadge } from '@/components/BreakingBadge'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'

import { NewsFeedEntry } from '../NewsFeedEntry'

export type NewsGroupProps = {
  group: NewsGroupOut
  source: ReaderEventSource
}

export const NewsGroup = ({ group, source }: NewsGroupProps) => {
  const sourceCount = group.entries.length
  const sourceLabel = sourceCount === 1 ? 'source' : 'sources'

  return (
    <Collapsible defaultOpen>
      <CollapsibleTrigger className="group flex w-full items-center gap-2 py-4 text-left">
        <ChevronDownIcon
          aria-hidden="true"
          className="size-4 shrink-0 text-muted-foreground transition-transform group-data-[panel-open]:rotate-180"
        />
        <span className="font-medium">{group.title}</span>
        <span className="text-sm text-muted-foreground">
          {group.is_breaking && (
            <>
              <BreakingBadge />
              <span aria-hidden="true">&nbsp;·&nbsp;</span>
            </>
          )}
          {sourceCount} {sourceLabel}
        </span>
      </CollapsibleTrigger>
      <CollapsiblePanel>
        <ul className="divide-y divide-border border-t border-border pl-9">
          {group.entries.map((entry) => (
            <li key={entry.id}>
              <NewsFeedEntry entry={entry} source={source} />
            </li>
          ))}
        </ul>
      </CollapsiblePanel>
    </Collapsible>
  )
}
