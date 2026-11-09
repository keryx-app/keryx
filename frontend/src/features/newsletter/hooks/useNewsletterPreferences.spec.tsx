import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '@/api/users'

import { useNewsletterPreferences } from './useNewsletterPreferences'

vi.mock('@/api/users', () => ({
  usersApi: {
    getMyNewsletter: vi.fn(),
    updateMyNewsletter: vi.fn(),
    deleteMyNewsletter: vi.fn(),
  },
}))

const getMock = vi.mocked(usersApi.getMyNewsletter)
const updateMock = vi.mocked(usersApi.updateMyNewsletter)
const deleteMock = vi.mocked(usersApi.deleteMyNewsletter)

const weekly = {
  frequency: 'weekly' as const,
  send_hour: 7,
  weekday: 'monday' as const,
  timezone: 'Europe/Athens',
  next_send_at: '2026-11-16T05:00:00Z',
}

const render = async (stored: typeof weekly | null) => {
  // @ts-expect-error only the fields the hook reads matter here
  getMock.mockResolvedValue({ data: stored })
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const hook = renderHook(() => useNewsletterPreferences(), { wrapper })
  await waitFor(() => expect(hook.result.current.isLoading).toBe(false))
  return hook
}

describe('useNewsletterPreferences', () => {
  beforeEach(() => {
    getMock.mockReset()
    updateMock.mockReset()
    deleteMock.mockReset()
  })

  it('does not fetch while disabled', () => {
    const queryClient = new QueryClient()
    renderHook(() => useNewsletterPreferences({ enabled: false }), {
      wrapper: ({ children }) => (
        <QueryClientProvider client={queryClient}>
          {children}
        </QueryClientProvider>
      ),
    })
    expect(getMock).not.toHaveBeenCalled()
  })

  it('loads the stored schedule into the form, not dirty', async () => {
    const { result } = await render(weekly)

    expect(result.current.form.state.values).toEqual({
      frequency: 'weekly',
      weekday: 'monday',
      send_hour: 7,
      timezone: 'Europe/Athens',
    })
    expect(result.current.isDirty).toBe(false)
    expect(result.current.nextSend).toBe('Monday 16 Nov, 07:00 (Europe/Athens)')
  })

  it('has no next send when the newsletter is off', async () => {
    const { result } = await render(null)

    expect(result.current.form.state.values.frequency).toBe('off')
    expect(result.current.nextSend).toBeNull()
    expect(result.current.isDirty).toBe(false)
  })

  it('becomes dirty on an edit and clean again on resync', async () => {
    const { result } = await render(weekly)

    act(() => result.current.form.setFieldValue('weekday', 'friday'))
    await waitFor(() => expect(result.current.isDirty).toBe(true))

    act(() => result.current.resync())
    await waitFor(() => expect(result.current.isDirty).toBe(false))
    expect(result.current.form.state.values.weekday).toBe('monday')
  })

  it('saves a schedule with PUT and shows the new next send', async () => {
    // @ts-expect-error only the fields the hook reads matter here
    updateMock.mockResolvedValue({
      data: {
        ...weekly,
        weekday: 'friday',
        next_send_at: '2026-11-13T05:00:00Z',
      },
    })
    const { result } = await render(weekly)

    act(() => result.current.form.setFieldValue('weekday', 'friday'))
    await act(async () => result.current.save())

    expect(updateMock).toHaveBeenCalledWith({
      frequency: 'weekly',
      send_hour: 7,
      weekday: 'friday',
      timezone: 'Europe/Athens',
    })
    await waitFor(() =>
      expect(result.current.nextSend).toBe(
        'Friday 13 Nov, 07:00 (Europe/Athens)',
      ),
    )
    expect(result.current.isDirty).toBe(false)
  })

  it('saving Off DELETEs the preference', async () => {
    // @ts-expect-error only the fields the hook reads matter here
    deleteMock.mockResolvedValue({ data: undefined })
    const { result } = await render(weekly)

    act(() => result.current.form.setFieldValue('frequency', 'off'))
    await act(async () => result.current.save())

    expect(deleteMock).toHaveBeenCalled()
    expect(updateMock).not.toHaveBeenCalled()
    await waitFor(() => expect(result.current.nextSend).toBeNull())
    expect(result.current.isDirty).toBe(false)
  })
})
