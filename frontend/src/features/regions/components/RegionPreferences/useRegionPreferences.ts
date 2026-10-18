import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { RegionPreference, RegionPreferenceIn } from '@/api/openapi'
import { usersApi } from '@/features/user/api/usersApi'
import { QueryKeys } from '@/lib/query-keys'

import {
  describeReach,
  groupRegionsForTree,
  nextAction,
  resolveInherited,
} from './utils'
import type { RegionPreferenceTag } from './utils'

export type { RegionPreferenceTag } from './utils'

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
  // Only explicit settings live here; absence means "inherit or default".
  // null until the user edits something, so the server's settings show as-is.
  const [pending, setPending] = useState<Levels | null>(null)
  const queryClient = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: [QueryKeys.UserRegions],
    queryFn: async () => {
      const response = await usersApi.listMyRegions()
      return response.data
    },
    enabled,
  })

  const serverLevels = useMemo<Levels>(
    () =>
      new Map(
        (data?.regions ?? [])
          .filter((r) => r.explicit)
          .map((r) => [r.id, r.preference] as const),
      ),
    [data],
  )
  const explicitLevels = pending ?? serverLevels

  const regions = useMemo<RegionPreferenceTag[]>(() => {
    const raw = data?.regions ?? []
    const byId = new Map(raw.map((r) => [r.id, r]))
    const resolved = raw.map((region) => {
      const explicitLevel = explicitLevels.get(region.id)
      const inherited = resolveInherited(region, byId, explicitLevels)
      return {
        ...region,
        explicit: explicitLevel !== undefined,
        preference: explicitLevel ?? 'normal',
        inherited,
        effective: explicitLevel ?? inherited?.level ?? 'normal',
      }
    })
    return resolved.map((region) => ({
      ...region,
      reach: describeReach(region, resolved),
    }))
  }, [data, explicitLevels])

  const groups = useMemo(() => groupRegionsForTree(regions), [regions])

  const updateLevels = (update: (levels: Levels) => void) => {
    setPending((current) => {
      const next = new Map(current ?? serverLevels)
      update(next)
      return next
    })
  }

  const resetRegion = (id: string) => {
    updateLevels((levels) => {
      levels.delete(id)
    })
  }

  const setLevel = (id: string, level: RegionPreference) => {
    const region = regions.find((r) => r.id === id)
    if (!region) return
    const action = nextAction(region, level)
    updateLevels((levels) => {
      if (action.type === 'reset') levels.delete(id)
      else levels.set(id, action.level)
    })
  }

  const { mutate, isPending: isSaving } = useMutation({
    mutationFn: async (preferences: RegionPreferenceIn[]) => {
      await usersApi.updateMyRegions({ preferences })
    },
    onSuccess: (_, preferences) => {
      // Match what the server now stores, so isDirty clears once it refetches.
      setPending(
        new Map(preferences.map((p) => [p.region_id, p.preference] as const)),
      )
      queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
      queryClient.invalidateQueries({ queryKey: [QueryKeys.UserRegions] })
      onSaved?.()
    },
  })

  // An explicit normal with no set ancestor changes nothing in scoring, so
  // it is never sent.
  const save = () =>
    mutate(
      regions
        .filter(
          (r) => r.explicit && !(r.preference === 'normal' && !r.inherited),
        )
        .sort((a, b) => a.name.localeCompare(b.name))
        .map((r) => ({ region_id: r.id, preference: r.preference })),
    )

  const resync = () => setPending(null)

  const isDirty = pending !== null && !sameLevels(pending, serverLevels)

  return {
    regions,
    groups,
    isLoading,
    isDirty,
    setLevel,
    resetRegion,
    save,
    isSaving,
    resync,
  }
}
