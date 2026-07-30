import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

import { useUserNews } from '../../hooks/useUserNews'

export const NewsTable = () => {
  const { news, isLoading, isError } = useUserNews()

  if (isLoading) return <p>Loading news…</p>

  if (isError) return <p>Failed to load news.</p>

  if (news.length === 0) return <p>No news to show.</p>

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Title</TableHead>
          <TableHead>Source</TableHead>
          <TableHead>Date</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {news.map((item) => (
          <TableRow key={item.id}>
            <TableCell>
              <a
                href={item.url}
                target="_blank"
                rel="noreferrer"
                className="hover:underline"
              >
                {item.title}
              </a>
            </TableCell>
            <TableCell>{item.news_source.name}</TableCell>
            <TableCell>{new Date(item.date).toLocaleDateString()}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
