import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference, TagPreference } from '@/api/openapi'
import { useEntityRules } from '@/features/entities/hooks/useEntityRules'
import { groupEntityRules } from '@/features/entities/utils/entityRuleGroups'
import { useNewsletterPreferences } from '@/features/newsletter/hooks/useNewsletterPreferences'
import { useRegionPreferences } from '@/features/regions/hooks/useRegionPreferences'
import type { SettingsTab } from '@/features/settings/components/SettingsSidebar'
import {
  groupCountriesByArea,
  listAlliances,
} from '@/features/regions/utils/regionGroups'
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

// EntitySearch fetches on its own; the page only places it.
vi.mock('@/features/entities/components/EntitySearch', () => ({
  EntitySearch: () => <div data-testid="entity-search" />,
}))

vi.mock('@/features/entities/hooks/useEntityRules', () => ({
  useEntityRules: vi.fn(),
}))

vi.mock('@/features/regions/hooks/useRegionPreferences', () => ({
  useRegionPreferences: vi.fn(),
}))

vi.mock('@/features/newsletter/hooks/useNewsletterPreferences', () => ({
  useNewsletterPreferences: vi.fn(),
}))

vi.mock('@/features/newsletter/components/NewsletterPreferencesFields', () => ({
  NewsletterPreferencesFields: ({
    nextSend,
    hasUnsavedChanges,
  }: {
    nextSend: string | null
    hasUnsavedChanges: boolean
  }) => (
    <div data-testid="newsletter-fields">
      {nextSend ?? 'off'}
      {hasUnsavedChanges ? ' (unsaved)' : ''}
    </div>
  ),
}))

vi.mock('@/features/settings/components/FeedSettingsFields', () => ({
  FeedSettingsFields: () => <div data-testid="feed-settings-fields" />,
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
const renderPage = (tab: SettingsTab) => {
  vi.spyOn(Route, 'useSearch').mockReturnValue({ tab })
  const Page = Route.options.component!
  return render(<Page />)
}

const useTopicPreferencesMock = vi.mocked(useTopicPreferences)
const useRegionPreferencesMock = vi.mocked(useRegionPreferences)
const useNewsletterPreferencesMock = vi.mocked(useNewsletterPreferences)

const useEntityRulesMock = vi.mocked(useEntityRules)

const baseEntityReturn = {
  groups: [] as ReturnType<typeof groupEntityRules>,
  isLoading: false,
  isError: false,
  retry: vi.fn(),
  remove: vi.fn(),
  removingId: null as string | null,
  removeFailed: false,
}

const baseNewsletterReturn = {
  form: {} as ReturnType<typeof useNewsletterPreferences>['form'],
  isLoading: false,
  isDirty: false,
  isSaving: false,
  save: vi.fn(),
  resync: vi.fn(),
  nextSend: null as string | null,
}

const baseTopicReturn = {
  tags: [],
  isLoading: false,
  setPreference: vi.fn(),
  save: vi.fn(),
  isSaving: false,
  resync: vi.fn(),
}

const baseRegionReturn = {
  alliances: [] as RegionOut[],
  areas: [] as ReturnType<typeof groupCountriesByArea>,
  isLoading: false,
  isDirty: false,
  setLevel: vi.fn(),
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
  kind: RegionOut['kind'],
  parent_id: string | null = null,
  preference: RegionPreference = 'normal',
): RegionOut => ({ id, name, kind, parent_id, preference })

const catalog = [
  region('r-europe', 'Europe', 'area'),
  region('r-eu', 'EU', 'alliance', null, 'priority'),
  region('r-france', 'France', 'country', 'r-europe'),
]

const withRegions = (overrides: Partial<typeof baseRegionReturn> = {}) => ({
  ...baseRegionReturn,
  alliances: listAlliances(catalog),
  areas: groupCountriesByArea(catalog),
  ...overrides,
})

describe('PreferencesPage', () => {
  beforeEach(() => {
    useEntityRulesMock.mockReset()
    useEntityRulesMock.mockReturnValue(baseEntityReturn)
    useTopicPreferencesMock.mockReset()
    useRegionPreferencesMock.mockReset()
    useTopicPreferencesMock.mockReturnValue(baseTopicReturn)
    useRegionPreferencesMock.mockReturnValue(baseRegionReturn)
    useNewsletterPreferencesMock.mockReset()
    useNewsletterPreferencesMock.mockReturnValue(baseNewsletterReturn)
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

  it('renders alliances and countries by area on the regions tab', () => {
    useRegionPreferencesMock.mockReturnValue(withRegions())
    renderPage('regions')

    expect(screen.getByRole('link', { name: 'Regions' })).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Regions', level: 2 }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Alliances', level: 3 }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Countries', level: 3 }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Europe', level: 4 }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'EU: Priority' }),
    ).toHaveAttribute('data-state', 'set')
  })

  it('shows a loading message while regions load', () => {
    useRegionPreferencesMock.mockReturnValue(withRegions({ isLoading: true }))
    renderPage('regions')

    expect(screen.getByText('Loading regions…')).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Alliances' }),
    ).not.toBeInTheDocument()
  })

  it('wires alliance and country level changes to setLevel', async () => {
    const setLevel = vi.fn()
    useRegionPreferencesMock.mockReturnValue(withRegions({ setLevel }))
    renderPage('regions')

    await userEvent.click(screen.getByRole('button', { name: 'EU: Fewer' }))
    await userEvent.click(screen.getByRole('button', { name: 'Toggle Europe' }))
    await userEvent.click(screen.getByRole('button', { name: 'France: Fewer' }))

    expect(setLevel).toHaveBeenCalledWith('r-eu', 'fewer')
    expect(setLevel).toHaveBeenCalledWith('r-france', 'fewer')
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

  it('renders the Newsletter tab with its heading and fields', () => {
    useNewsletterPreferencesMock.mockReturnValue({
      ...baseNewsletterReturn,
      nextSend: 'Monday 16 Nov, 07:00 (Europe/Athens)',
    })
    renderPage('newsletter')

    expect(
      screen.getByRole('heading', { name: 'Newsletter', level: 2 }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Get the top stories in your topics by email, daily or weekly.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByTestId('newsletter-fields')).toHaveTextContent(
      'Monday 16 Nov, 07:00 (Europe/Athens)',
    )
  })

  it('only fetches the newsletter on its own tab', () => {
    renderPage('topics')
    expect(useNewsletterPreferencesMock).toHaveBeenCalledWith({
      enabled: false,
    })

    renderPage('newsletter')
    expect(useNewsletterPreferencesMock).toHaveBeenLastCalledWith({
      enabled: true,
    })
  })

  it('disables Save and Discard on the newsletter tab until something changes', () => {
    renderPage('newsletter')

    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Discard' })).toBeDisabled()
  })

  it('saves and discards newsletter edits, flagging unsaved changes', async () => {
    const save = vi.fn()
    const resync = vi.fn()
    useNewsletterPreferencesMock.mockReturnValue({
      ...baseNewsletterReturn,
      isDirty: true,
      save,
      resync,
    })
    renderPage('newsletter')

    expect(screen.getByTestId('newsletter-fields')).toHaveTextContent(
      '(unsaved)',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))

    expect(save).toHaveBeenCalled()
    expect(resync).toHaveBeenCalled()
  })

  it('reads tab=newsletter from the URL and falls back to topics otherwise', () => {
    const validate = Route.options.validateSearch as (
      s: Record<string, unknown>,
    ) => { tab: string }

    expect(validate({ tab: 'newsletter' })).toEqual({ tab: 'newsletter' })
    expect(validate({ tab: 'nope' })).toEqual({ tab: 'topics' })
  })

  it('renders the Entities tab with its groups and no Save or Discard', () => {
    useEntityRulesMock.mockReturnValue({
      ...baseEntityReturn,
      groups: groupEntityRules([
        {
          entity: { id: 'e-nato', name: 'NATO' },
          rule: 'follow',
          updated_at: '2026-11-24T10:00:00Z',
        },
      ]),
    })
    renderPage('entities')

    expect(
      screen.getByRole('heading', { name: 'Entities', level: 2 }),
    ).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Following' })).toHaveTextContent(
      'NATO',
    )
    expect(
      screen.queryByRole('button', { name: 'Save' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Discard' }),
    ).not.toBeInTheDocument()
  })

  it('wires the remove button to useEntityRules', async () => {
    const remove = vi.fn()
    useEntityRulesMock.mockReturnValue({
      ...baseEntityReturn,
      remove,
      groups: groupEntityRules([
        {
          entity: { id: 'e-nato', name: 'NATO' },
          rule: 'mute',
          updated_at: '2026-11-24T10:00:00Z',
        },
      ]),
    })
    renderPage('entities')

    await userEvent.click(screen.getByRole('button', { name: 'Remove NATO' }))
    expect(remove).toHaveBeenCalledWith('e-nato')
  })

  it('shows the entity search on the Entities tab only', () => {
    renderPage('topics')
    expect(screen.queryByTestId('entity-search')).not.toBeInTheDocument()

    renderPage('entities')
    expect(screen.getByTestId('entity-search')).toBeInTheDocument()
  })

  it('only fetches entity rules on their own tab', () => {
    renderPage('topics')
    expect(useEntityRulesMock).toHaveBeenCalledWith({ enabled: false })

    renderPage('entities')
    expect(useEntityRulesMock).toHaveBeenLastCalledWith({ enabled: true })
  })

  it('accepts tab=entities from the URL', () => {
    const validate = Route.options.validateSearch as (
      s: Record<string, unknown>,
    ) => { tab: string }

    expect(validate({ tab: 'entities' })).toEqual({ tab: 'entities' })
  })

  it('renders the Feed tab with its settings and no Save or Discard', () => {
    renderPage('feed')

    expect(
      screen.getByRole('heading', { name: 'Feed', level: 2 }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('feed-settings-fields')).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Save' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Discard' }),
    ).not.toBeInTheDocument()
  })

  it('shows the feed settings on the Feed tab only', () => {
    renderPage('topics')

    expect(screen.queryByTestId('feed-settings-fields')).not.toBeInTheDocument()
  })

  it('accepts tab=feed from the URL', () => {
    const validate = Route.options.validateSearch as (
      s: Record<string, unknown>,
    ) => { tab: string }

    expect(validate({ tab: 'feed' })).toEqual({ tab: 'feed' })
  })
})
