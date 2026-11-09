import { useId, useMemo, useState } from 'react'
import { ChevronsUpDownIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from '@/components/ui/popover'
import { listTimezones } from '@/features/newsletter/utils/timezones'

export type TimezoneComboboxProps = {
  value: string
  onChange: (timezone: string) => void
  /** id of the visible label, for the trigger's accessible name. */
  labelId: string
}

// A searchable picker over every IANA timezone the browser knows.
export const TimezoneCombobox = ({
  value,
  onChange,
  labelId,
}: TimezoneComboboxProps) => {
  const [open, setOpen] = useState(false)
  const valueId = useId()
  const zones = useMemo(() => listTimezones(value), [value])

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        render={
          <Button
            variant="outline"
            role="combobox"
            aria-expanded={open}
            aria-labelledby={`${labelId} ${valueId}`}
            className="w-full justify-between font-normal"
          />
        }
      >
        <span id={valueId}>{value}</span>
        <ChevronsUpDownIcon className="size-4 text-muted-foreground" />
      </PopoverTrigger>
      <PopoverContent className="w-(--anchor-width) p-0" align="start">
        <Command>
          <CommandInput placeholder="Search timezones…" />
          <CommandList>
            <CommandEmpty>No timezone found.</CommandEmpty>
            <CommandGroup>
              {zones.map((zone) => (
                <CommandItem
                  key={zone}
                  value={zone}
                  data-checked={zone === value}
                  onSelect={() => {
                    onChange(zone)
                    setOpen(false)
                  }}
                >
                  {zone}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  )
}
