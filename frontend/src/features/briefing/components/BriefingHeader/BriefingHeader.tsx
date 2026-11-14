import type { Tier } from '../../utils/briefingView'

export type BriefingHeaderProps = {
  since: string
  storyCount: number
  newCount: number
  jumpLinks: { id: Tier; label: string; count: number }[]
  canExpand: boolean
  allExpanded: boolean
  onToggleAll: () => void
}

export const BriefingHeader = ({
  since,
  storyCount,
  newCount,
  jumpLinks,
  canExpand,
  allExpanded,
  onToggleAll,
}: BriefingHeaderProps) => (
  <header className="flex flex-col gap-4">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h2 className="text-3xl font-semibold tracking-tight">
          Here’s what you missed
        </h2>
        <p className="mt-2 text-sm text-muted-foreground">
          {`Since ${since} · ${storyCount} ${storyCount === 1 ? 'story' : 'stories'} · ${newCount} new`}
        </p>
      </div>
      {canExpand && (
        <button
          type="button"
          onClick={onToggleAll}
          className="h-9 rounded-full border border-border px-4 text-sm font-medium hover:bg-muted"
        >
          {allExpanded ? 'Collapse all' : 'Expand all'}
        </button>
      )}
    </div>
    <nav aria-label="Briefing sections" className="flex flex-wrap gap-2">
      {jumpLinks.map((link) => (
        <a
          key={link.id}
          href={`#briefing-${link.id}`}
          className="inline-flex items-center gap-2 rounded-full border border-border px-3 py-1 text-sm hover:bg-muted"
        >
          {link.label}{' '}
          <span className="text-muted-foreground">{link.count}</span>
        </a>
      ))}
    </nav>
  </header>
)
