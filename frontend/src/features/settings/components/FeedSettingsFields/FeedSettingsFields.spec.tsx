import type { ReactNode } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

import { FeedSettingsFields } from '.'

vi.mock('@/api/users', () => ({
  usersApi: { getMyFeedSettings: vi.fn(), updateMyFeedSettings: vi.fn() },
}))

const getMock = vi.mocked(usersApi.getMyFeedSettings)
const updateMock = vi.mocked(usersApi.updateMyFeedSettings)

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

describe('FeedSettingsFields', () => {
  beforeEach(() => {
    getMock.mockReset()
    updateMock.mockReset()
  })

  it('shows the saved Hide paywalled value', async () => {
    // @ts-expect-error only data matters here
    getMock.mockResolvedValue({ data: { hide_paywalled: true } })

    renderFields()

    expect(await hidePaywalledSwitch()).toBeChecked()
  })

  it('shows the switch off when the reader has not hidden paywalled articles', async () => {
    // @ts-expect-error only data matters here
    getMock.mockResolvedValue({ data: { hide_paywalled: false } })

    renderFields()

    expect(await hidePaywalledSwitch()).not.toBeChecked()
  })

  it('saves straight away when flipped and refetches All news', async () => {
    // @ts-expect-error only data matters here
    getMock.mockResolvedValue({ data: { hide_paywalled: false } })
    // @ts-expect-error only data matters here
    updateMock.mockResolvedValue({ data: { hide_paywalled: true } })
    const { invalidate } = renderFields()

    await userEvent.click(await hidePaywalledSwitch())

    expect(updateMock).toHaveBeenCalledWith({ hide_paywalled: true })
    await waitFor(() => expect(hidePaywalledSwitch()).resolves.toBeChecked())
    expect(invalidate).toHaveBeenCalledWith({ queryKey: [QueryKeys.News] })
  })

  it('says so when saving fails and keeps the saved value', async () => {
    // @ts-expect-error only data matters here
    getMock.mockResolvedValue({ data: { hide_paywalled: false } })
    updateMock.mockRejectedValue(new Error('boom'))
    renderFields()

    await userEvent.click(await hidePaywalledSwitch())

    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't save")
    expect(await hidePaywalledSwitch()).not.toBeChecked()
  })

  it('says so when the settings fail to load', async () => {
    getMock.mockRejectedValue(new Error('boom'))

    renderFields()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      "Couldn't load your feed settings",
    )
  })
})
