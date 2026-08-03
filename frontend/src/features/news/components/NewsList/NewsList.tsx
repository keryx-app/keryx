import { useUserNews } from '../../hooks/useUserNews'

const RELATIVE_TIME_FORMATTER = new Intl.RelativeTimeFormat('en', {
  numeric: 'always',
})

const RELATIVE_TIME_DIVISIONS: Array<{
  amount: number
  unit: Intl.RelativeTimeFormatUnit
}> = [
  { amount: 60, unit: 'second' },
  { amount: 60, unit: 'minute' },
  { amount: 24, unit: 'hour' },
  { amount: 7, unit: 'day' },
  { amount: 4.34524, unit: 'week' },
  { amount: 12, unit: 'month' },
  { amount: Number.POSITIVE_INFINITY, unit: 'year' },
]

const formatRelativeTime = (date: string) => {
  let duration = (new Date(date).getTime() - Date.now()) / 1000

  for (const division of RELATIVE_TIME_DIVISIONS) {
    if (Math.abs(duration) < division.amount) {
      return RELATIVE_TIME_FORMATTER.format(Math.round(duration), division.unit)
    }
    duration /= division.amount
  }

  return RELATIVE_TIME_FORMATTER.format(Math.round(duration), 'year')
}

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
