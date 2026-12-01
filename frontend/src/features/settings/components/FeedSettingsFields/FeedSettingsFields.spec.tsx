import type { ReactNode } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { FeedSettingsOut } from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

import { FeedSettingsFields } from '.'

vi.mock('@/api/users', () => ({
  usersApi: { getMyFeedSettings: vi.fn(), updateMyFeedSettings: vi.fn() },
}))

const getMock = vi.mocked(usersApi.getMyFeedSettings)
const updateMock = vi.mocked(usersApi.updateMyFeedSettings)

const DEFAULTS: FeedSettingsOut = {
  hide_paywalled: false,
  include_breaking_news: true,
}

const saved = (settings: Partial<FeedSettingsOut> = {}) => {
  // @ts-expect-error only data matters here
  getMock.mockResolvedValue({ data: { ...DEFAULTS, ...settings } })
}

const stores = (settings: Partial<FeedSettingsOut>) => {
  // @ts-expect-error only data matters here
  updateMock.mockResolvedValue({ data: { ...DEFAULTS, ...settings } })
}

const renderFields = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  render(<FeedSettingsFields />, { wrapper })
  return { invalidate }
}

const hidePaywalledSwitch = () =>
  screen.findByRole('switch', { name: /hide paywalled articles/i })

const breakingSwitch = () =>
  screen.findByRole('switch', { name: /include breaking news/i })

describe('FeedSettingsFields', () => {
  beforeEach(() => {
    getMock.mockReset()
    updateMock.mockReset()
  })

  it('shows Include breaking news on and Hide paywalled off by default', async () => {
    saved()

    renderFields()

    expect(await breakingSwitch()).toBeChecked()
    expect(await hidePaywalledSwitch()).not.toBeChecked()
    expect(
      screen.getByText(/even from regions you don't follow/i),
    ).toBeInTheDocument()
  })

  it('shows the saved values', async () => {
    saved({ hide_paywalled: true, include_breaking_news: false })

    renderFields()

    expect(await breakingSwitch()).not.toBeChecked()
    expect(await hidePaywalledSwitch()).toBeChecked()
  })

  it('saves only Include breaking news when it is turned off', async () => {
    saved()
    stores({ include_breaking_news: false })
    renderFields()

    await userEvent.click(await breakingSwitch())

    expect(updateMock).toHaveBeenCalledWith({ include_breaking_news: false })
    await waitFor(() => expect(breakingSwitch()).resolves.not.toBeChecked())
    expect(await hidePaywalledSwitch()).not.toBeChecked()
  })

  it('saves only Hide paywalled when it is flipped', async () => {
    saved()
    stores({ hide_paywalled: true })
    renderFields()

    await userEvent.click(await hidePaywalledSwitch())

    expect(updateMock).toHaveBeenCalledWith({ hide_paywalled: true })
    await waitFor(() => expect(hidePaywalledSwitch()).resolves.toBeChecked())
    expect(await breakingSwitch()).toBeChecked()
  })

  it('refetches All news, Top stories and story pages after saving', async () => {
    saved()
    stores({ include_breaking_news: false })
    const { invalidate } = renderFields()

    await userEvent.click(await breakingSwitch())

    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: [QueryKeys.News] }),
    )
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: [QueryKeys.TopStories],
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: [QueryKeys.Story] })
  })

  it('says so when saving fails and keeps the saved value', async () => {
    saved()
    updateMock.mockRejectedValue(new Error('boom'))
    renderFields()

    await userEvent.click(await breakingSwitch())

    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't save")
    expect(await breakingSwitch()).toBeChecked()
  })

  it('says so when the settings fail to load', async () => {
    getMock.mockRejectedValue(new Error('boom'))

    renderFields()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      "Couldn't load your feed settings",
    )
  })
})
