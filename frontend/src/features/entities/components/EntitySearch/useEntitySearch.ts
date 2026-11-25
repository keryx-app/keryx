import { useState } from 'react'

import {
  useEntityRulesQuery,
  useSetEntityRuleMutation,
} from '@/api/entityPreferences'
import type { EntityRule, EntitySearchResultOut } from '@/api/openapi'
import { useEntitySearchQuery } from '@/features/entities/api/queries/useEntitySearchQuery'
import { useDebouncedValue } from '@/hooks/useDebouncedValue'

export type EntitySearchResult = EntitySearchResultOut & {
  rule: EntityRule | null
}

// The API rejects shorter queries.
export const MIN_QUERY_LENGTH = 2
export const SEARCH_DEBOUNCE_MS = 300

// Lowercases and folds Greek final sigma (JS turns a word-final 'Σ' into 'ς',
// Postgres lower() gives 'σ') so stale-result matching agrees with the server.
const normalise = (text: string) => text.toLowerCase().replaceAll('ς', 'σ')

// The search field on the Entities settings tab: suggests entities as the
// reader types, labels each with the rule already set, and follows the one
// they pick. The shared mutation refetches the rules list, the feed and the
// Briefing, so the pick shows up in the list below.
export const useEntitySearch = () => {
  const [query, setQueryState] = useState('')
  const [isListOpen, setIsListOpen] = useState(false)
  const [lastPickedName, setLastPickedName] = useState<string | null>(null)

  const trimmed = query.trim()
  const term = useDebouncedValue(trimmed, SEARCH_DEBOUNCE_MS)
  const search = useEntitySearchQuery({
    q: term,
    enabled: term.length >= MIN_QUERY_LENGTH,
  })
  const rules = useEntityRulesQuery()
  const setRule = useSetEntityRuleMutation()

  const ruleById = new Map(
    (rules.data ?? []).map((r) => [r.entity.id, r.rule] as const),
  )
  // Fresh results are the server's answer and are shown as-is. While the
  // debounce or the next request is pending the previous query's results
  // linger, so only those that still match the typed text may be picked.
  const isFresh = term === trimmed && !search.isPlaceholderData
  const typed = normalise(trimmed)
  const results: EntitySearchResult[] = (search.data ?? [])
    .filter((entity) => isFresh || normalise(entity.name).startsWith(typed))
    .map((entity) => ({
      ...entity,
      rule: ruleById.get(entity.id) ?? null,
    }))

  return {
    query,
    setQuery: (value: string) => {
      setQueryState(value)
      setIsListOpen(true)
      setRule.reset()
    },
    open: () => setIsListOpen(true),
    close: () => setIsListOpen(false),
    isOpen: isListOpen && trimmed.length >= MIN_QUERY_LENGTH,
    results,
    isSearching: term !== trimmed || search.isFetching,
    isError: search.isError,
    // Clears straight away; the list below fills in once the rules refetch.
    follow: (entity: EntitySearchResult) => {
      setLastPickedName(entity.name)
      setQueryState('')
      setIsListOpen(false)
      setRule.mutate({ entityId: entity.id, rule: 'follow' })
    },
    followFailedFor: setRule.isError ? lastPickedName : null,
  }
}
