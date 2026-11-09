import type {
  NewsletterPreferenceIn,
  NewsletterPreferenceOut,
  Weekday,
} from '@/api/openapi'
import type { NewsletterDraft } from '@/features/newsletter/types'
import { browserTimezone } from '@/features/newsletter/utils/timezones'

const DEFAULT_HOUR = 7

export const HOURS = Array.from({ length: 24 }, (_, hour) => ({
  value: hour,
  label: `${String(hour).padStart(2, '0')}:00`,
}))

export const WEEKDAYS: { value: Weekday; label: string }[] = [
  { value: 'monday', label: 'Mon' },
  { value: 'tuesday', label: 'Tue' },
  { value: 'wednesday', label: 'Wed' },
  { value: 'thursday', label: 'Thu' },
  { value: 'friday', label: 'Fri' },
  { value: 'saturday', label: 'Sat' },
  { value: 'sunday', label: 'Sun' },
]

export const toDraft = (
  preference: NewsletterPreferenceOut | null | undefined,
): NewsletterDraft =>
  preference
    ? {
        frequency: preference.frequency,
        weekday: preference.weekday ?? 'monday',
        send_hour: preference.send_hour,
        timezone: preference.timezone,
      }
    : {
        frequency: 'off',
        weekday: 'monday',
        send_hour: DEFAULT_HOUR,
        timezone: browserTimezone(),
      }

/** Equal as far as saving goes: fields the frequency doesn't use are ignored. */
export const sameDraft = (a: NewsletterDraft, b: NewsletterDraft): boolean => {
  if (a.frequency !== b.frequency) return false
  if (a.frequency === 'off') return true
  if (a.send_hour !== b.send_hour || a.timezone !== b.timezone) return false
  return a.frequency !== 'weekly' || a.weekday === b.weekday
}

export const toPayload = (draft: NewsletterDraft): NewsletterPreferenceIn => {
  if (draft.frequency === 'off') {
    throw new Error('An Off newsletter is deleted, not saved')
  }
  return {
    frequency: draft.frequency,
    send_hour: draft.send_hour,
    weekday: draft.frequency === 'weekly' ? draft.weekday : null,
    timezone: draft.timezone,
  }
}
