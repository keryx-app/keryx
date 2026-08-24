import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import type { ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import { TableHead } from '@/components/ui/table'

export type SortDirection = 'asc' | 'desc'

export type SortableTableHeadProps = {
  children: ReactNode
  direction: SortDirection | null
  onSort: () => void
}

export const SortableTableHead = ({
  children,
  direction,
  onSort,
}: SortableTableHeadProps) => {
  const Icon =
    direction === 'asc'
      ? ArrowUp
      : direction === 'desc'
        ? ArrowDown
        : ArrowUpDown
  const ariaSort =
    direction === 'asc'
      ? 'ascending'
      : direction === 'desc'
        ? 'descending'
        : 'none'

  return (
    <TableHead aria-sort={ariaSort}>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={onSort}
        className="h-auto gap-1 px-1 font-medium"
      >
        {children}
        <Icon className="size-3.5 text-muted-foreground" />
      </Button>
    </TableHead>
  )
}
