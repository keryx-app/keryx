import { LoadingIndicator } from '@/components/LoadingIndicator'

import { useUserNews } from '../../hooks/useUserNews'
import { formatRelativeTime } from './utils'

export const NewsList = () => {
  const { news, isLoading, isFetching, isError } = useUserNews()

  if (isLoading || isFetching) return <LoadingIndicator label="Loading news…" />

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
          <p className="flex flex-wrap items-center text-sm text-muted-foreground">
            <span>{item.news_source.name}</span>
            {item.tag && (
              <>
                <span aria-hidden="true"> | </span>
                <span className="px-1">{item.tag.title}</span>
              </>
            )}
            <span aria-hidden="true"> | </span>
            <span>{formatRelativeTime(item.date)}</span>
          </p>
        </li>
      ))}
    </ul>
  )
}
