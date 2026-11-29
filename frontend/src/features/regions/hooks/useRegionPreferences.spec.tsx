import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

import { useRegionPreferences } from './useRegionPreferences'

vi.mock('@/api/users', () => ({
  usersApi: { listMyRegions: vi.fn(), updateMyRegions: vi.fn() },
}))

const listMyRegionsMock = vi.mocked(usersApi.listMyRegions)
const updateMyRegionsMock = vi.mocked(usersApi.updateMyRegions)

const region = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null = null,
  preference: RegionPreference = 'normal',
): RegionOut => ({ id, name, kind, parent_id, preference })

const catalog = [
  region('r-europe', 'Europe', 'area'),
  region('r-asia', 'Asia Pacific', 'area'),
  region('r-eu', 'EU', 'alliance', null, 'priority'),
  region('r-nato', 'NATO', 'alliance'),
  region('r-france', 'France', 'country', 'r-europe'),
  region('r-germany', 'Germany', 'country', 'r-europe', 'fewer'),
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
  await waitFor(() => expect(hook.result.current.alliances).toHaveLength(2))
  return { ...hook, queryClient }
}

type Hook = ReturnType<typeof useRegionPreferences>

const levelOf = (result: { current: Hook }, id: string) =>
  [
    ...result.current.alliances,
    ...result.current.areas.flatMap((g) => g.countries),
  ].find((r) => r.id === id)?.preference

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

  it('splits the catalog into alliances and countries grouped by area', async () => {
    const { result } = await renderLoaded()

    expect(result.current.alliances.map((r) => r.name)).toEqual(['EU', 'NATO'])
    expect(
      result.current.areas.map(({ area, countries, setCount }) => [
        area.name,
        countries.map((c) => c.name),
        setCount,
      ]),
    ).toEqual([
      ['Asia Pacific', ['Japan'], 0],
      ['Europe', ['France', 'Germany'], 1],
    ])
  })

  it("shows each region's stored level, with no inheritance", async () => {
    const { result } = await renderLoaded()

    expect(levelOf(result, 'r-eu')).toBe('priority')
    // France is an EU member, but the EU's level never reaches it.
    expect(levelOf(result, 'r-france')).toBe('normal')
    expect(levelOf(result, 'r-germany')).toBe('fewer')
  })

  it('setLevel sets a level, and clicking it again sets Normal', async () => {
    const { result } = await renderLoaded()

    act(() => result.current.setLevel('r-japan', 'priority'))
    expect(levelOf(result, 'r-japan')).toBe('priority')

    act(() => result.current.setLevel('r-japan', 'priority'))
    expect(levelOf(result, 'r-japan')).toBe('normal')
  })

  it('setLevel to Normal clears a stored level', async () => {
    const { result } = await renderLoaded()

    act(() => result.current.setLevel('r-eu', 'normal'))

    expect(levelOf(result, 'r-eu')).toBe('normal')
    expect(result.current.isDirty).toBe(true)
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
    act(() => result.current.setLevel('r-eu', 'fewer'))

    act(() => result.current.resync())

    expect(levelOf(result, 'r-eu')).toBe('priority')
    expect(result.current.isDirty).toBe(false)
  })

  it('save sends every level that is not Normal, invalidates news + user regions, then calls onSaved', async () => {
    const onSaved = vi.fn()
    const { result, queryClient } = await renderLoaded({ onSaved })
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')
    act(() => result.current.setLevel('r-japan', 'fewer'))

    act(() => result.current.save())

    await waitFor(() =>
      expect(updateMyRegionsMock).toHaveBeenCalledWith({
        preferences: [
          { region_id: 'r-eu', preference: 'priority' },
          { region_id: 'r-germany', preference: 'fewer' },
          { region_id: 'r-japan', preference: 'fewer' },
        ],
      }),
    )
    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: [QueryKeys.News] })
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: [QueryKeys.UserRegions],
      })
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: [QueryKeys.TopStories],
      })
      expect(onSaved).toHaveBeenCalled()
    })
  })

  it('save sends nothing for a region set back to Normal', async () => {
    const { result } = await renderLoaded()
    act(() => result.current.setLevel('r-eu', 'normal'))
    act(() => result.current.setLevel('r-germany', 'normal'))

    act(() => result.current.save())

    await waitFor(() =>
      expect(updateMyRegionsMock).toHaveBeenCalledWith({ preferences: [] }),
    )
  })
})
