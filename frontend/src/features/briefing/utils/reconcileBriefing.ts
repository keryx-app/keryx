import type { BriefingOut } from '@/api/openapi'

export type ReconciledBriefing = {
  /** What the Briefing tab shows. */
  displayed: BriefingOut | null
  /** A different briefing the server now serves, waiting behind the badge. */
  next: BriefingOut | null
}

/** Copies text and counts from `latest` into `displayed`, keeping its items
 * and their order exactly as they are. */
const fillTexts = (
  displayed: BriefingOut,
  latest: BriefingOut,
): BriefingOut => {
  const fresh = new Map(latest.items.map((item) => [item.candidate_id, item]))
  return {
    ...displayed,
    new_count: latest.new_count,
    remaining_count: latest.remaining_count,
    items: displayed.items.map((item) => {
      const update = fresh.get(item.candidate_id)
      return update
        ? {
            ...item,
            headline: update.headline,
            summary: update.summary,
            summary_pending: update.summary_pending,
          }
        : item
    }),
  }
}

/**
 * Merges a fresh `GET /briefings/current` into what's on screen (KER-182).
 * The order of a briefing someone is reading never changes: the same
 * opened briefing only gets new text, and a different briefing waits as
 * `next` until the reader taps the Briefing tab.
 */
export const reconcileBriefing = (
  displayed: BriefingOut | null,
  latest: BriefingOut | null,
): ReconciledBriefing => {
  if (latest === null) return { displayed, next: null }
  if (displayed === null) return { displayed: latest, next: null }
  if (latest.id !== displayed.id) return { displayed, next: latest }
  if (displayed.opened_at === null) return { displayed: latest, next: null }
  return { displayed: fillTexts(displayed, latest), next: null }
}
