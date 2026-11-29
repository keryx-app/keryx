import { Link } from '@tanstack/react-router'

import { buttonVariants } from '@/components/ui/button'
import { Spinner } from '@/components/ui/spinner'

import { useUnsubscribeResult } from './useUnsubscribeResult'

type UnsubscribeResultProps = {
  /** The signed token from the email's unsubscribe link. */
  token: string
}

const MESSAGES = {
  success: {
    title: "You've been unsubscribed",
    body: "You won't get the Keryx newsletter any more. You can turn it back on in your settings.",
    action: 'Newsletter settings',
  },
  invalid: {
    title: 'This unsubscribe link is invalid',
    body: 'It may have been copied incompletely. You can turn the newsletter off in your settings instead.',
    action: 'Go to settings',
  },
  error: {
    title: "We couldn't unsubscribe you",
    body: 'Something went wrong. Try the link again, or turn the newsletter off in your settings.',
    action: 'Go to settings',
  },
} as const

export const UnsubscribeResult = ({ token }: UnsubscribeResultProps) => {
  const status = useUnsubscribeResult(token)

  if (status === 'pending') {
    return (
      <div className="flex flex-col items-center gap-3 text-sm text-muted-foreground">
        <Spinner className="size-6" />
        <p>Unsubscribing…</p>
      </div>
    )
  }

  const { title, body, action } = MESSAGES[status]

  return (
    <div className="flex flex-col items-center gap-4 text-center">
      <h1 className="text-2xl font-bold text-foreground">{title}</h1>
      <p className="text-sm text-muted-foreground">{body}</p>
      <Link
        to="/settings/preferences"
        search={{ tab: 'newsletter' }}
        className={buttonVariants({
          variant: status === 'success' ? 'outline' : 'default',
        })}
      >
        {action}
      </Link>
    </div>
  )
}
