import { useUserNews } from '../../hooks/useUserNews'
import { formatRelativeTime } from './utils'

export const NewsList = () => {
  const { news, isLoading, isError } = useUserNews()

  if (isLoading) return <p>Loading news…</p>

  if (isError) return <p>Failed to load news.</p>

  if (news.length === 0) return <p>No news to show.</p>

  return (
    <ul className="divide-y divide-border">
      {news.map((item) => (
        <li key={item.id} className="py-4">
          <a
            href={item.url}
            target="_blank"
            rel="noreferrer"
            className="font-medium hover:underline"
          >
            {item.title}
          </a>
          <p className="text-sm text-muted-foreground">
            {item.news_source.name} | {formatRelativeTime(item.date)}
          </p>
        </li>
      ))}
    </ul>
  )
}
