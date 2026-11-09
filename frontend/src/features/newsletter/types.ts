import type { NewsletterFrequency, Weekday } from '@/api/openapi'

/** What the reader picks; 'off' is "no stored preference". */
export type NewsletterChoice = 'off' | NewsletterFrequency

/** The editable form state. weekday/send_hour/timezone keep a value even
 * when the chosen frequency doesn't use them, so switching back restores
 * what the reader had. */
export type NewsletterDraft = {
  frequency: NewsletterChoice
  weekday: Weekday
  send_hour: number
  timezone: string
}
