import { LoadingIndicator } from '@/components/LoadingIndicator'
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
  const { newsSources, isLoading, isError } = useNewsSourceStatsTable()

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
          <TableHead>Total ingested</TableHead>
          <TableHead>Ingested last 24h</TableHead>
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
