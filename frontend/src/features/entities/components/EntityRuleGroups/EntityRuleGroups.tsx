import { Button } from '@/components/ui/button'
import { EntityRuleRow } from '@/features/entities/components/EntityRuleRow'
import type { EntityRuleGroup } from '@/features/entities/utils/entityRuleGroups'

export type EntityRuleGroupsProps = {
  groups: EntityRuleGroup[]
  isLoading: boolean
  isError: boolean
  onRetry: () => void
  onRemove: (entityId: string) => void
  removingId: string | null
  removeFailed: boolean
}

export const EntityRuleGroups = ({
  groups,
  isLoading,
  isError,
  onRetry,
  onRemove,
  removingId,
  removeFailed,
}: EntityRuleGroupsProps) => {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading entities…</p>
  }

  if (isError) {
    return (
      <div role="alert" className="flex items-center gap-3 text-sm">
        <span>{"Couldn't load your entities."}</span>
        <Button variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      </div>
    )
  }

  if (groups.length === 0) {
    return (
      <div className="rounded-md border border-dashed p-6 text-sm">
        <p className="font-medium">
          {"You haven't followed, lowered or muted any entities yet."}
        </p>
        <p className="mt-1 text-muted-foreground">
          {
            'Entities are the people, organisations and places stories are about. Search above to follow one, or use the chips on any story in your feed to follow, see less of or mute it.'
          }
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {removeFailed && (
        <p role="alert" className="text-sm text-destructive">
          {"Couldn't remove that entity. Try again."}
        </p>
      )}
      {groups.map((group) => {
        const headingId = `entity-group-${group.rule}`
        return (
          <section key={group.rule} aria-labelledby={headingId}>
            <h3 id={headingId} className="text-lg font-semibold">
              {group.title}
            </h3>
            <p className="mt-1 text-sm text-muted-foreground">
              {group.description}
            </p>
            <ul className="mt-2 divide-y">
              {group.rules.map((rule) => (
                <EntityRuleRow
                  key={rule.entity.id}
                  rule={rule}
                  isRemoving={removingId === rule.entity.id}
                  disabled={removingId !== null}
                  onRemove={onRemove}
                />
              ))}
            </ul>
          </section>
        )
      })}
    </div>
  )
}
