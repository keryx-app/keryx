import { useMemo, useState } from 'react'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import { useUpdateUserRegionsMutation } from '@/features/regions/api/mutations/useUpdateUserRegionsMutation'
import { useUserRegionsQuery } from '@/features/regions/api/queries/useUserRegionsQuery'
import {
  groupCountriesByArea,
  listAlliances,
  nextLevel,
} from '@/features/regions/utils/regionGroups'

type UseRegionPreferencesOptions = {
  /** Gates the regions request; the inactive settings tab passes false. Defaults to true. */
  enabled?: boolean
  /** Called after a successful save, once cache invalidation has been queued. */
  onSaved?: () => void
}

type Levels = Map<string, RegionPreference>

const sameLevels = (a: Levels, b: Levels) =>
  a.size === b.size && [...a].every(([id, level]) => b.get(id) === level)

export const useRegionPreferences = ({
  enabled = true,
  onSaved,
}: UseRegionPreferencesOptions = {}) => {
  // Only Fewer and Priority live here; absence means Normal, matching what
  // the backend stores. null until the user edits something, so the server's
  // settings show as-is.
  const [pending, setPending] = useState<Levels | null>(null)

  const { data, isLoading } = useUserRegionsQuery({ enabled })

  const serverLevels = useMemo<Levels>(
    () =>
      new Map(
        (data?.regions ?? [])
          .filter((r) => r.preference !== 'normal')
          .map((r) => [r.id, r.preference] as const),
      ),
    [data],
  )
  const levels = pending ?? serverLevels

  const regions = useMemo<RegionOut[]>(
    () =>
      (data?.regions ?? []).map((region) => ({
        ...region,
        preference: levels.get(region.id) ?? 'normal',
      })),
    [data, levels],
  )

  const alliances = useMemo(() => listAlliances(regions), [regions])
  const areas = useMemo(() => groupCountriesByArea(regions), [regions])

  const setLevel = (id: string, level: RegionPreference) => {
    setPending((current) => {
      const next = new Map(current ?? serverLevels)
      const resolved = nextLevel(next.get(id) ?? 'normal', level)
      if (resolved === 'normal') next.delete(id)
      else next.set(id, resolved)
      return next
    })
  }

  const { mutate, isPending: isSaving } = useUpdateUserRegionsMutation({
    onSuccess: (preferences) => {
      // Match what the server now stores, so isDirty clears once it refetches.
      setPending(
        new Map(preferences.map((p) => [p.region_id, p.preference] as const)),
      )
      onSaved?.()
    },
  })

  const save = () =>
    mutate(
      regions
        .filter((r) => r.preference !== 'normal')
        .sort((a, b) => a.name.localeCompare(b.name))
        .map((r) => ({ region_id: r.id, preference: r.preference })),
    )

  const resync = () => setPending(null)

  const isDirty = pending !== null && !sameLevels(pending, serverLevels)

  return {
    alliances,
    areas,
    isLoading,
    isDirty,
    setLevel,
    save,
    isSaving,
    resync,
  }
}
