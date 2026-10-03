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

import { useNewsFeedStatsTable } from './useNewsFeedStatsTable'

export const NewsFeedStatsTable = () => {
  const { newsFeeds, isLoading, isError, sortBy, sortDir, toggleSort } =
    useNewsFeedStatsTable()

  if (isLoading) return <LoadingIndicator label="Loading news feeds…" />

  if (isError) return <p>Failed to load news feeds.</p>

  if (newsFeeds.length === 0) return <p>No news feeds configured.</p>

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
        {newsFeeds.map((feed) => (
          <TableRow key={feed.id}>
            <TableCell>{feed.name}</TableCell>
            <TableCell>{feed.feed_url}</TableCell>
            <TableCell>{feed.feed_type}</TableCell>
            <TableCell>{feed.stats.total_ingested}</TableCell>
            <TableCell>{feed.stats.ingested_last_24h}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
