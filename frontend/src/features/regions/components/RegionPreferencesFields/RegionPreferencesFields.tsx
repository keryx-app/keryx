import type { RegionOut, RegionPreference } from '@/api/openapi'
import { AllianceList } from '@/features/regions/components/AllianceList'
import { CountriesByArea } from '@/features/regions/components/CountriesByArea'
import type { RegionArea } from '@/features/regions/types'

export type RegionPreferencesFieldsProps = {
  alliances: RegionOut[]
  areas: RegionArea[]
  isLoading: boolean
  onLevelChange: (id: string, level: RegionPreference) => void
}

// The region-preference controls shared by the settings page and onboarding.
export const RegionPreferencesFields = ({
  alliances,
  areas,
  isLoading,
  onLevelChange,
}: RegionPreferencesFieldsProps) =>
  isLoading ? (
    <p className="text-sm text-muted-foreground">Loading regions…</p>
  ) : (
    <div className="flex flex-col gap-6">
      <AllianceList alliances={alliances} onLevelChange={onLevelChange} />
      <CountriesByArea areas={areas} onLevelChange={onLevelChange} />
    </div>
  )
