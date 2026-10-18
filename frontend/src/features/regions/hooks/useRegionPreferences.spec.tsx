import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import { usersApi } from '@/features/user/api/usersApi'
import { QueryKeys } from '@/lib/query-keys'

import { useRegionPreferences } from './useRegionPreferences'

vi.mock('@/features/user/api/usersApi', () => ({
  usersApi: { listMyRegions: vi.fn(), updateMyRegions: vi.fn() },
}))

const listMyRegionsMock = vi.mocked(usersApi.listMyRegions)
const updateMyRegionsMock = vi.mocked(usersApi.updateMyRegions)

const region = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null,
  explicit?: RegionPreference,
): RegionOut => ({
  id,
  name,
  kind,
  parent_id,
  preference: explicit ?? 'normal',
  explicit: explicit !== undefined,
})

const catalog = [
  region('r-europe', 'Europe', 'broad_region', null, 'priority'),
  region('r-asia', 'Asia Pacific', 'broad_region', null),
  region('r-eu', 'EU', 'bloc', 'r-europe'),
  region('r-nordics', 'Nordics', 'bloc', 'r-europe'),
  region('r-france', 'France', 'country', 'r-eu'),
  region('r-germany', 'Germany', 'country', 'r-eu', 'normal'),
  region('r-norway', 'Norway', 'country', 'r-europe'),
  region('r-japan', 'Japan', 'country', 'r-asia'),
]

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { wrapper, queryClient }
}

const renderLoaded = async (options?: { onSaved?: () => void }) => {
  const { wrapper, queryClient } = createWrapper()
  const hook = renderHook(() => useRegionPreferences(options), { wrapper })
  await waitFor(() =>
    expect(hook.result.current.regions).toHaveLength(catalog.length),
  )
  return { ...hook, queryClient }
}

const find = (regions: { id: string }[], id: string) =>
  regions.find((r) => r.id === id)

describe('useRegionPreferences', () => {
  beforeEach(() => {
    listMyRegionsMock.mockReset()
    updateMyRegionsMock.mockReset()
    // @ts-expect-error only the fields the hook reads matter here
    listMyRegionsMock.mockResolvedValue({ data: { regions: catalog } })
    // @ts-expect-error only the fields the hook reads matter here
    updateMyRegionsMock.mockResolvedValue({ data: { regions: [] } })
  })

  it('does not fetch while disabled', () => {
    const { wrapper } = createWrapper()
    renderHook(() => useRegionPreferences({ enabled: false }), { wrapper })
    expect(listMyRegionsMock).not.toHaveBeenCalled()
  })

  it("resolves each region's effective level, including inheritance and overrides", async () => {
    const { result } = await renderLoaded()

    expect(find(result.current.regions, 'r-france')).toEqual(
      expect.objectContaining({
        explicit: false,
        effective: 'priority',
        inherited: {
          level: 'priority',
          fromId: 'r-europe',
          fromName: 'Europe',
        },
      }),
    )
    expect(find(result.current.regions, 'r-germany')).toEqual(
      expect.objectContaining({ explicit: true, effective: 'normal' }),
    )
    expect(find(result.current.regions, 'r-japan')).toEqual(
      expect.objectContaining({ effective: 'normal', inherited: null }),
    )
  })

  it('reports how far a set broad region reaches', async () => {
    const { result } = await renderLoaded()

    expect(find(result.current.regions, 'r-europe')).toEqual(
      expect.objectContaining({ reach: { applied: 2, total: 3 } }),
    )
    expect(find(result.current.regions, 'r-eu')).toEqual(
      expect.objectContaining({ reach: null }),
    )
  })

  it('arranges the catalog into one group per broad region', async () => {
    const { result } = await renderLoaded()

    const [asia, europe] = result.current.groups
    expect(asia.broadRegion.name).toBe('Asia Pacific')
    expect(asia.unaffiliated.map((r) => r.name)).toEqual(['Japan'])
    expect(
      europe.blocs.map(({ bloc, members }) => [
        bloc.name,
        members.map((m) => m.name),
      ]),
    ).toEqual([
      ['EU', ['France', 'Germany']],
      ['Nordics', []],
    ])
    expect(europe.unaffiliated.map((r) => r.name)).toEqual(['Norway'])
  })

  it('setLevel sets an explicit level on an untouched region, and a second click clears it', async () => {
    const { result } = await renderLoaded()

    act(() => result.current.setLevel('r-japan', 'priority'))
    expect(find(result.current.regions, 'r-japan')).toEqual(
      expect.objectContaining({ explicit: true, effective: 'priority' }),
    )

    act(() => result.current.setLevel('r-japan', 'priority'))
    expect(find(result.current.regions, 'r-japan')).toEqual(
      expect.objectContaining({ explicit: false, effective: 'normal' }),
    )
  })

  it('setLevel on the level a region already inherits pins it explicitly', async () => {
    const { result } = await renderLoaded()

    act(() => result.current.setLevel('r-france', 'priority'))

    expect(find(result.current.regions, 'r-france')).toEqual(
      expect.objectContaining({
        explicit: true,
        preference: 'priority',
        effective: 'priority',
      }),
    )
    expect(updateMyRegionsMock).not.toHaveBeenCalled()
  })

  it('resetRegion clears an explicit setting so the region inherits again', async () => {
    const { result } = await renderLoaded()

    act(() => result.current.resetRegion('r-germany'))

    expect(find(result.current.regions, 'r-germany')).toEqual(
      expect.objectContaining({ explicit: false, effective: 'priority' }),
    )
  })

  it('tracks isDirty against the server state', async () => {
    const { result } = await renderLoaded()
    expect(result.current.isDirty).toBe(false)

    act(() => result.current.setLevel('r-japan', 'fewer'))
    expect(result.current.isDirty).toBe(true)

    act(() => result.current.setLevel('r-japan', 'fewer'))
    expect(result.current.isDirty).toBe(false)
  })

  it('resync discards pending edits back to server state', async () => {
    const { result } = await renderLoaded()
    act(() => result.current.resetRegion('r-europe'))

    act(() => result.current.resync())

    expect(find(result.current.regions, 'r-europe')).toEqual(
      expect.objectContaining({ explicit: true, effective: 'priority' }),
    )
    expect(result.current.isDirty).toBe(false)
  })

  it('save sends explicit settings, invalidates news + user regions, then calls onSaved', async () => {
    const onSaved = vi.fn()
    const { result, queryClient } = await renderLoaded({ onSaved })
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')
    act(() => result.current.setLevel('r-japan', 'fewer'))

    act(() => result.current.save())

    await waitFor(() =>
      expect(updateMyRegionsMock).toHaveBeenCalledWith({
        preferences: [
          { region_id: 'r-europe', preference: 'priority' },
          { region_id: 'r-germany', preference: 'normal' },
          { region_id: 'r-japan', preference: 'fewer' },
        ],
      }),
    )
    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: [QueryKeys.News] })
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: [QueryKeys.UserRegions],
      })
      expect(onSaved).toHaveBeenCalled()
    })
  })

  it('save drops an explicit normal that no longer overrides anything', async () => {
    const { result } = await renderLoaded()
    act(() => result.current.resetRegion('r-europe'))

    act(() => result.current.save())

    await waitFor(() =>
      expect(updateMyRegionsMock).toHaveBeenCalledWith({ preferences: [] }),
    )
  })
})
