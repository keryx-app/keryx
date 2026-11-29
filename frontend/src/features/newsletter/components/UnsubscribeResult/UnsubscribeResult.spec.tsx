import type { ReactNode } from 'react'
import { StrictMode } from 'react'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { newsletterApi } from '../../api/newsletterApi'
import { UnsubscribeResult } from './UnsubscribeResult'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({
      to,
      search,
      children,
    }: {
      to: string
      search?: { tab: string }
      children?: ReactNode
    }) => <a href={search ? `${to}?tab=${search.tab}` : to}>{children}</a>,
  }
})

vi.mock('../../api/newsletterApi', () => ({
  newsletterApi: { unsubscribeNewsletter: vi.fn() },
}))

const unsubscribeMock = vi.mocked(newsletterApi.unsubscribeNewsletter)

const renderResult = (token: string) => {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false } },
  })
  return render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <UnsubscribeResult token={token} />
      </QueryClientProvider>
    </StrictMode>,
  )
}

const settingsLink = (name: string) =>
  screen.getByRole('link', { name }).getAttribute('href')

describe('UnsubscribeResult', () => {
  beforeEach(() => {
    unsubscribeMock.mockReset()
  })

  it('shows a loading state while the request runs', () => {
    unsubscribeMock.mockReturnValueOnce(new Promise(() => {}))
    renderResult('a-token')

    expect(screen.getByText('Unsubscribing…')).toBeInTheDocument()
    expect(screen.getByRole('status')).toBeInTheDocument()
  })

  it('unsubscribes once with the token, even under StrictMode', async () => {
    // @ts-expect-error only the fields the hook reads matter here
    unsubscribeMock.mockResolvedValue({ data: { unsubscribed: true } })
    renderResult('a-token')

    await screen.findByText("You've been unsubscribed")
    expect(unsubscribeMock).toHaveBeenCalledTimes(1)
    expect(unsubscribeMock).toHaveBeenCalledWith('a-token')
  })

  it('confirms the unsubscribe and links to the newsletter settings', async () => {
    // @ts-expect-error only the fields the hook reads matter here
    unsubscribeMock.mockResolvedValue({ data: { unsubscribed: true } })
    renderResult('a-token')

    expect(
      await screen.findByRole('heading', { name: "You've been unsubscribed" }),
    ).toBeInTheDocument()
    expect(settingsLink('Newsletter settings')).toBe(
      '/settings/preferences?tab=newsletter',
    )
  })

  it('says the link is invalid when the backend rejects the token', async () => {
    unsubscribeMock.mockRejectedValue({
      isAxiosError: true,
      response: { status: 400, data: { detail: 'bad token' } },
    })
    renderResult('tampered')

    expect(
      await screen.findByRole('heading', {
        name: 'This unsubscribe link is invalid',
      }),
    ).toBeInTheDocument()
    expect(settingsLink('Go to settings')).toBe(
      '/settings/preferences?tab=newsletter',
    )
  })

  it('says the link is invalid without calling the backend when there is no token', () => {
    renderResult('')

    expect(
      screen.getByRole('heading', { name: 'This unsubscribe link is invalid' }),
    ).toBeInTheDocument()
    expect(unsubscribeMock).not.toHaveBeenCalled()
  })

  it('shows a generic error for other failures', async () => {
    unsubscribeMock.mockRejectedValue(new Error('network down'))
    renderResult('a-token')

    expect(
      await screen.findByRole('heading', {
        name: "We couldn't unsubscribe you",
      }),
    ).toBeInTheDocument()
    expect(settingsLink('Go to settings')).toBe(
      '/settings/preferences?tab=newsletter',
    )
  })
})
