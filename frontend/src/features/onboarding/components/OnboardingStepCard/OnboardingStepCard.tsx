import type { ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export type OnboardingStepCardProps = {
  step: number
  totalSteps: number
  title: string
  description: string
  submitLabel: string
  /** Swaps the submit label for "Saving…". */
  isSaving: boolean
  /** Disables both actions (saving, or finishing onboarding). */
  disabled: boolean
  onSkip: () => void
  onSubmit: () => void
  /** Widens the card from max-w-lg to max-w-2xl. */
  wide?: boolean
  children: ReactNode
}

export const OnboardingStepCard = ({
  step,
  totalSteps,
  title,
  description,
  submitLabel,
  isSaving,
  disabled,
  onSkip,
  onSubmit,
  wide = false,
  children,
}: OnboardingStepCardProps) => (
  <div className="flex flex-1 items-center justify-center p-4">
    <div
      className={cn(
        'w-full rounded-lg border border-border bg-card p-6 shadow-sm',
        wide ? 'max-w-2xl' : 'max-w-lg',
      )}
    >
      <p className="mb-2 text-xs font-medium tracking-wide text-muted-foreground uppercase">
        Step {step} of {totalSteps}
      </p>
      <h1 className="mb-1 text-2xl font-bold text-foreground">{title}</h1>
      <p className="mb-6 text-sm text-muted-foreground">{description}</p>

      {children}

      <div className="mt-6 flex justify-end gap-2">
        <Button variant="outline" onClick={() => onSkip()} disabled={disabled}>
          Skip for now
        </Button>
        <Button onClick={() => onSubmit()} disabled={disabled}>
          {isSaving ? 'Saving…' : submitLabel}
        </Button>
      </div>
    </div>
  </div>
)
