'use client'

import { Radio as RadioPrimitive } from '@base-ui/react/radio'
import { RadioGroup as RadioGroupPrimitive } from '@base-ui/react/radio-group'

import { cn } from '@/lib/utils'

function RadioGroup({ className, ...props }: RadioGroupPrimitive.Props) {
  return (
    <RadioGroupPrimitive
      data-slot="radio-group"
      className={cn(
        'inline-flex shrink-0 gap-0.5 rounded-md bg-muted p-0.5',
        className,
      )}
      {...props}
    />
  )
}

function RadioGroupItem({
  className,
  children,
  ...props
}: RadioPrimitive.Root.Props) {
  return (
    <RadioPrimitive.Root
      data-slot="radio-group-item"
      className={cn(
        'cursor-pointer rounded px-2.5 py-1 text-xs font-medium text-muted-foreground',
        'transition-colors outline-none select-none',
        'hover:text-foreground',
        'focus-visible:ring-2 focus-visible:ring-ring',
        'data-checked:bg-background data-checked:text-foreground data-checked:shadow-sm',
        'data-disabled:cursor-not-allowed data-disabled:opacity-50',
        className,
      )}
      {...props}
    >
      {children}
    </RadioPrimitive.Root>
  )
}

export { RadioGroup, RadioGroupItem }
