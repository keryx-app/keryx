import { LoadingIndicator } from '@/components/LoadingIndicator'
import { SortableTableHead } from '@/components/SortableTableHead'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

import { useIngestStatsPanel } from './useIngestStatsPanel'

export const IngestStatsPanel = () => {
  const {
    startDate,
    endDate,
    setStartDate,
    setEndDate,
    reset,
    distribution,
    uncategorizedCount,
    resolvedStartDate,
    resolvedEndDate,
    isLoading,
    isFetching,
    isError,
    sortBy,
    sortDir,
    toggleSort,
  } = useIngestStatsPanel()

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label
            htmlFor="start-date"
            className="text-sm font-medium text-foreground"
          >
            Start date
          </label>
          <input
            id="start-date"
            type="date"
            value={startDate}
            onChange={(event) => setStartDate(event.target.value)}
            className="rounded-md border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-ring focus:outline-none"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label
            htmlFor="end-date"
            className="text-sm font-medium text-foreground"
          >
            End date
          </label>
          <input
            id="end-date"
            type="date"
            value={endDate}
            onChange={(event) => setEndDate(event.target.value)}
            className="rounded-md border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-ring focus:outline-none"
          />
        </div>
        <Button variant="outline" size="sm" onClick={reset}>
          Reset
        </Button>
      </div>

      {isLoading || isFetching ? (
        <LoadingIndicator label="Loading tagging health…" />
      ) : isError ? (
        <p>Failed to load tagging health.</p>
      ) : (
        <>
          <p className="mb-4 text-sm text-muted-foreground">
            Showing {resolvedStartDate} to {resolvedEndDate} ·{' '}
            {uncategorizedCount}{' '}
            {uncategorizedCount === 1
              ? 'uncategorized entry'
              : 'uncategorized entries'}
          </p>
          {distribution.length === 0 ? (
            <p>No tagged entries in this range.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Category</TableHead>
                  <TableHead>Tag</TableHead>
                  <SortableTableHead
                    direction={sortBy === 'count' ? sortDir : null}
                    onSort={() => toggleSort('count')}
                  >
                    Count
                  </SortableTableHead>
                  <SortableTableHead
                    direction={
                      sortBy === 'category_percentage' ? sortDir : null
                    }
                    onSort={() => toggleSort('category_percentage')}
                  >
                    Category %
                  </SortableTableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {distribution.map((entry) => (
                  <TableRow key={entry.tag_id}>
                    <TableCell>{entry.category_name}</TableCell>
                    <TableCell>{entry.tag_title}</TableCell>
                    <TableCell>{entry.count}</TableCell>
                    <TableCell>
                      {entry.category_percentage.toFixed(1)}%
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </>
      )}
    </div>
  )
}
