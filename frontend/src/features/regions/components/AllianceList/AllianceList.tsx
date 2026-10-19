import type { RegionOut, RegionPreference } from '@/api/openapi'
import { RegionRow } from '@/features/regions/components/RegionRow'

export type AllianceListProps = {
  alliances: RegionOut[]
  onLevelChange: (id: string, level: RegionPreference) => void
}

export const AllianceList = ({
  alliances,
  onLevelChange,
}: AllianceListProps) => (
  <section
    aria-labelledby="alliances-heading"
    className="rounded-lg border border-border bg-card"
  >
    <div className="px-4 pt-4 pb-2">
      <h3 id="alliances-heading" className="text-lg font-semibold">
        Alliances
      </h3>
      <p className="text-sm text-muted-foreground">
        Stories about the alliance as a body. Setting the EU doesn&apos;t change
        stories about France.
      </p>
    </div>
    <ul className="divide-y divide-border/60">
      {alliances.map((alliance) => (
        <li key={alliance.id}>
          <RegionRow region={alliance} onLevelChange={onLevelChange} />
        </li>
      ))}
    </ul>
  </section>
)
