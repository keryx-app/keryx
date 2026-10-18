import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference, TagPreference } from '@/api/openapi'
import { useRegionPreferences } from '@/features/regions/hooks/useRegionPreferences'
import type {
  InheritedLevel,
  RegionPreferenceTag,
} from '@/features/regions/types'
import { groupRegionsForTree } from '@/features/regions/utils/regionHierarchy'
import type * as TopicPreferencesModule from '@/features/tags/components/TopicPreferences'
import { useTopicPreferences } from '@/features/tags/components/TopicPreferences'

import { Route } from './preferences'

vi.mock(
  '@/features/tags/components/TopicPreferences',
  async (importOriginal) => {
    const actual = await importOriginal<typeof TopicPreferencesModule>()
    return { ...actual, useTopicPreferences: vi.fn() }
  },
)

vi.mock('@/features/regions/hooks/useRegionPreferences', () => ({
  useRegionPreferences: vi.fn(),
}))

// RequireAuth resolves the session against the API; the page itself is what's
// under test here.
vi.mock('@/features/user/components/RequireAuth', () => ({
  RequireAuth: ({ children }: { children?: ReactNode }) => <>{children}</>,
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={to}>{children}</a>
    ),
  }
})

// Renders the route's component as the router would for ?tab=<tab>.
const renderPage = (tab: 'topics' | 'regions') => {
  vi.spyOn(Route, 'useSearch').mockReturnValue({ tab })
  const Page = Route.options.component!
  return render(<Page />)
}

const useTopicPreferencesMock = vi.mocked(useTopicPreferences)
const useRegionPreferencesMock = vi.mocked(useRegionPreferences)

const baseTopicReturn = {
  tags: [],
  isLoading: false,
  setPreference: vi.fn(),
  save: vi.fn(),
  isSaving: false,
  resync: vi.fn(),
}

const baseRegionReturn = {
  regions: [],
  groups: [],
  isLoading: false,
  isDirty: false,
  setLevel: vi.fn(),
  resetRegion: vi.fn(),
  save: vi.fn(),
  isSaving: false,
  resync: vi.fn(),
}

const tag = (
  id: string,
  title: string,
  name: string,
  preference: TagPreference = 'normal',
) => ({ id, title, category: { id: name.toLowerCase(), name }, preference })

const region = (
  id: string,
  name: string,
  opts: {
    kind?: RegionOut['kind']
    parent_id?: string | null
    explicit?: RegionPreference
    inherited?: InheritedLevel | null
  } = {},
): RegionPreferenceTag => ({
  id,
  name,
  kind: opts.kind ?? 'country',
  parent_id: opts.parent_id ?? null,
  preference: opts.explicit ?? 'normal',
  explicit: opts.explicit !== undefined,
  inherited: opts.inherited ?? null,
  effective: opts.explicit ?? opts.inherited?.level ?? 'normal',
  reach: null,
})

const europe = region('r-europe', 'Europe', {
  kind: 'broad_region',
  explicit: 'priority',
})
const france = region('r-france', 'France', {
  parent_id: europe.id,
  inherited: { level: 'priority', fromId: europe.id, fromName: 'Europe' },
})

const withRegions = (overrides: Partial<typeof baseRegionReturn> = {}) => ({
  ...baseRegionReturn,
  regions: [europe, france],
  groups: groupRegionsForTree([europe, france]),
  ...overrides,
})

describe('PreferencesPage', () => {
  beforeEach(() => {
    useTopicPreferencesMock.mockReset()
    useRegionPreferencesMock.mockReset()
    useTopicPreferencesMock.mockReturnValue(baseTopicReturn)
    useRegionPreferencesMock.mockReturnValue(baseRegionReturn)
  })

  it('renders the Preferences header and a link back to news', () => {
    renderPage('topics')

    expect(
      screen.getByRole('heading', { name: 'Preferences', level: 1 }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /back to news/i })).toHaveAttribute(
      'href',
      '/news',
    )
  })

  it('renders the Topics sidebar entry and the Topics panel heading', () => {
    renderPage('topics')

    expect(screen.getByRole('link', { name: 'Topics' })).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Topics', level: 2 }),
    ).toBeInTheDocument()
  })

  it('renders a 3-way control per tag from useTopicPreferences', () => {
    useTopicPreferencesMock.mockReturnValue({
      ...baseTopicReturn,
      tags: [tag('t1', 'AI', 'Technology', 'priority')],
    })
    renderPage('topics')

    expect(screen.getByRole('radio', { name: 'AI: Priority' })).toBeChecked()
  })

  it('calls save when Save is clicked on the topics tab', async () => {
    const save = vi.fn()
    useTopicPreferencesMock.mockReturnValue({ ...baseTopicReturn, save })
    renderPage('topics')

    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(save).toHaveBeenCalled()
  })

  it('calls resync when Discard is clicked on the topics tab', async () => {
    const resync = vi.fn()
    useTopicPreferencesMock.mockReturnValue({ ...baseTopicReturn, resync })
    renderPage('topics')

    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
    expect(resync).toHaveBeenCalled()
  })

  it('disables Discard and Save while saving the topics tab', () => {
    useTopicPreferencesMock.mockReturnValue({
      ...baseTopicReturn,
      isSaving: true,
    })
    renderPage('topics')

    expect(screen.getByRole('button', { name: 'Discard' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
  })

  it('renders the region tree on the regions tab', () => {
    useRegionPreferencesMock.mockReturnValue(withRegions())
    renderPage('regions')

    expect(screen.getByRole('link', { name: 'Regions' })).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Regions', level: 2 }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Europe', level: 3 }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'France: Priority' }),
    ).toHaveAttribute('data-state', 'inherited')
  })

  it('wires level changes to setLevel and Clear to resetRegion', async () => {
    const setLevel = vi.fn()
    const resetRegion = vi.fn()
    useRegionPreferencesMock.mockReturnValue(
      withRegions({ setLevel, resetRegion }),
    )
    renderPage('regions')

    await userEvent.click(screen.getByRole('button', { name: 'France: Fewer' }))
    await userEvent.click(screen.getByRole('button', { name: 'Clear Europe' }))

    expect(setLevel).toHaveBeenCalledWith('r-france', 'fewer')
    expect(resetRegion).toHaveBeenCalledWith('r-europe')
  })

  it('disables Save and Discard on the regions tab until something changes', () => {
    useRegionPreferencesMock.mockReturnValue(withRegions({ isDirty: false }))
    renderPage('regions')

    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Discard' })).toBeDisabled()
  })

  it('saves and discards region edits once something has changed', async () => {
    const save = vi.fn()
    const resync = vi.fn()
    useRegionPreferencesMock.mockReturnValue(
      withRegions({ isDirty: true, save, resync }),
    )
    renderPage('regions')

    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))

    expect(save).toHaveBeenCalled()
    expect(resync).toHaveBeenCalled()
  })
})
