import { MailIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { TimezoneCombobox } from '@/features/newsletter/components/TimezoneCombobox'
import type { NewsletterForm } from '@/features/newsletter/hooks/useNewsletterForm'
import type { NewsletterChoice } from '@/features/newsletter/types'
import { HOURS, WEEKDAYS } from '@/features/newsletter/utils/newsletterDraft'

const FREQUENCIES: {
  value: NewsletterChoice
  label: string
  description: string
}[] = [
  { value: 'off', label: 'Off', description: 'No newsletter.' },
  {
    value: 'daily',
    label: 'Daily',
    description: 'Every day, at the time you pick.',
  },
  {
    value: 'weekly',
    label: 'Weekly',
    description: 'Once a week, on the day and time you pick.',
  },
]

export type NewsletterPreferencesFieldsProps = {
  form: NewsletterForm
  isLoading: boolean
  /** The saved schedule, formatted; null when the newsletter is off. */
  nextSend: string | null
  hasUnsavedChanges: boolean
}

export const NewsletterPreferencesFields = ({
  form,
  isLoading,
  nextSend,
  hasUnsavedChanges,
}: NewsletterPreferencesFieldsProps) => {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading newsletter…</p>
  }

  return (
    <div className="flex max-w-xl flex-col gap-6">
      <form.Field name="frequency">
        {(field) => (
          <div className="flex flex-col gap-2">
            <span id="newsletter-frequency" className="text-sm font-medium">
              How often
            </span>
            <RadioGroup
              aria-labelledby="newsletter-frequency"
              value={field.state.value}
              onValueChange={(value) =>
                field.handleChange(value as NewsletterChoice)
              }
              className="flex w-full flex-col gap-2 bg-transparent p-0"
            >
              {FREQUENCIES.map((option) => (
                <RadioGroupItem
                  key={option.value}
                  value={option.value}
                  className="flex w-full flex-col items-start gap-0.5 rounded-lg border px-4 py-3 text-left text-sm text-foreground data-checked:border-foreground data-checked:shadow-none"
                >
                  <span className="font-medium">{option.label}</span>
                  <span className="font-normal text-muted-foreground">
                    {option.description}
                  </span>
                </RadioGroupItem>
              ))}
            </RadioGroup>
          </div>
        )}
      </form.Field>

      <form.Subscribe selector={(state) => state.values.frequency}>
        {(frequency) => (
          <>
            {frequency === 'weekly' && (
              <form.Field name="weekday">
                {(field) => (
                  <div className="flex flex-col gap-2">
                    <span id="newsletter-day" className="text-sm font-medium">
                      Day
                    </span>
                    <div
                      role="group"
                      aria-labelledby="newsletter-day"
                      className="flex flex-wrap gap-1.5"
                    >
                      {WEEKDAYS.map((day) => (
                        <Button
                          key={day.value}
                          type="button"
                          variant={
                            field.state.value === day.value
                              ? 'default'
                              : 'outline'
                          }
                          aria-pressed={field.state.value === day.value}
                          onClick={() => field.handleChange(day.value)}
                          className="min-w-13"
                        >
                          {day.label}
                        </Button>
                      ))}
                    </div>
                  </div>
                )}
              </form.Field>
            )}

            {frequency !== 'off' && (
              <div className="grid gap-4 sm:grid-cols-2">
                <form.Field name="send_hour">
                  {(field) => (
                    <div className="flex flex-col gap-2">
                      <span
                        id="newsletter-time"
                        className="text-sm font-medium"
                      >
                        Time
                      </span>
                      <Select
                        items={HOURS.map((h) => ({
                          value: String(h.value),
                          label: h.label,
                        }))}
                        value={String(field.state.value)}
                        onValueChange={(value) =>
                          field.handleChange(Number(value))
                        }
                      >
                        <SelectTrigger
                          aria-labelledby="newsletter-time"
                          className="w-full"
                        >
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {HOURS.map((hour) => (
                            <SelectItem
                              key={hour.value}
                              value={String(hour.value)}
                            >
                              {hour.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <span className="text-sm text-muted-foreground">
                        Local time in the timezone you pick.
                      </span>
                    </div>
                  )}
                </form.Field>

                <form.Field name="timezone">
                  {(field) => (
                    <div className="flex flex-col gap-2">
                      <span
                        id="newsletter-timezone"
                        className="text-sm font-medium"
                      >
                        Timezone
                      </span>
                      <TimezoneCombobox
                        value={field.state.value}
                        onChange={field.handleChange}
                        labelId="newsletter-timezone"
                      />
                      <span className="text-sm text-muted-foreground">
                        Defaults to your browser&apos;s timezone.
                      </span>
                    </div>
                  )}
                </form.Field>
              </div>
            )}
          </>
        )}
      </form.Subscribe>

      <div className="flex items-start gap-3 border-t pt-4 text-sm">
        <MailIcon
          className="mt-0.5 size-4 shrink-0 text-muted-foreground"
          aria-hidden
        />
        <div role="status">
          <p>
            {nextSend
              ? `Next newsletter: ${nextSend}`
              : 'Your newsletter is off.'}
          </p>
          {hasUnsavedChanges && (
            <p className="mt-0.5 text-muted-foreground">
              You have unsaved changes. Save to update your schedule.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
