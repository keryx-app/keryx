import type { SummaryQuotaOut } from '@/api/openapi'

const formatResetDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  })

export const SummaryQuota = ({ quota }: { quota: SummaryQuotaOut }) => {
  const text = quota.can_generate
    ? `${Math.max(quota.limit - quota.used, 0)} of ${quota.limit} left this month`
    : `Monthly limit reached · resets ${formatResetDate(quota.resets_at)}`

  return <p className="text-xs text-muted-foreground">{text}</p>
}
