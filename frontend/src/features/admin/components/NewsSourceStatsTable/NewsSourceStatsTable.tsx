import { LoadingIndicator } from '@/components/LoadingIndicator'
import { SortableTableHead } from '@/components/SortableTableHead'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

import { useNewsSourceStatsTable } from './useNewsSourceStatsTable'

export const NewsSourceStatsTable = () => {
  const { newsSources, isLoading, isError, sortBy, sortDir, toggleSort } =
    useNewsSourceStatsTable()

  if (isLoading) return <LoadingIndicator label="Loading news sources…" />

  if (isError) return <p>Failed to load news sources.</p>

  if (newsSources.length === 0) return <p>No news sources configured.</p>

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Name</TableHead>
          <TableHead>Feed URL</TableHead>
          <TableHead>Feed type</TableHead>
          <SortableTableHead
            direction={sortBy === 'total_ingested' ? sortDir : null}
            onSort={() => toggleSort('total_ingested')}
          >
            Total ingested
          </SortableTableHead>
          <SortableTableHead
            direction={sortBy === 'ingested_last_24h' ? sortDir : null}
            onSort={() => toggleSort('ingested_last_24h')}
          >
            Ingested last 24h
          </SortableTableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {newsSources.map((source) => (
          <TableRow key={source.id}>
            <TableCell>{source.name}</TableCell>
            <TableCell>{source.feed_url}</TableCell>
            <TableCell>{source.feed_type}</TableCell>
            <TableCell>{source.stats.total_ingested}</TableCell>
            <TableCell>{source.stats.ingested_last_24h}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
