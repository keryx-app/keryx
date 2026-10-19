import type { RegionPreference } from '@/api/openapi'
import { RegionAreaCard } from '@/features/regions/components/RegionAreaCard'
import type { RegionArea } from '@/features/regions/types'

export type CountriesByAreaProps = {
  areas: RegionArea[]
  onLevelChange: (id: string, level: RegionPreference) => void
}

export const CountriesByArea = ({
  areas,
  onLevelChange,
}: CountriesByAreaProps) => (
  <section aria-labelledby="countries-heading" className="flex flex-col gap-3">
    <div>
      <h3 id="countries-heading" className="text-lg font-semibold">
        Countries
      </h3>
      <p className="text-sm text-muted-foreground">
        Grouped by part of the world to make them easier to find. Areas
        themselves can&apos;t be set.
      </p>
    </div>
    {areas.map((group) => (
      <RegionAreaCard
        key={group.area.id}
        group={group}
        onLevelChange={onLevelChange}
      />
    ))}
  </section>
)
