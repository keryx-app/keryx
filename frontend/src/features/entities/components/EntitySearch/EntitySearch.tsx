import {
  Command,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import { ENTITY_RULE_TITLES } from '@/features/entities/utils/entityRuleGroups'

import { useEntitySearch } from './useEntitySearch'

export type EntitySearchProps = Record<string, never>

const LABEL = 'Follow a person, team or organisation'

const formatArticleCount = (count: number) =>
  `${count} ${count === 1 ? 'article' : 'articles'}`

// An inline combobox: suggestions drop down under the field as the reader
// types, and picking one follows that entity.
export const EntitySearch = () => {
  const {
    query,
    setQuery,
    open,
    close,
    isOpen,
    results,
    isSearching,
    isError,
    follow,
    followFailedFor,
  } = useEntitySearch()

  return (
    <div className="mb-6">
      <Command
        shouldFilter={false}
        label={LABEL}
        className="relative overflow-visible bg-transparent p-0"
      >
        <CommandInput
          placeholder={LABEL}
          value={query}
          onValueChange={setQuery}
          onFocus={open}
          onBlur={close}
          onKeyDown={(event) => {
            if (event.key === 'Escape') close()
            if (event.key === 'ArrowDown') open()
          }}
        />
        {isOpen && (
          <CommandList
            // Keeps focus in the input so its onBlur doesn't close the list
            // before a clicked option registers.
            onMouseDown={(event) => event.preventDefault()}
            className="absolute top-full left-0 z-10 mt-1 w-full rounded-md border bg-popover p-1 shadow-md"
          >
            {isError ? (
              <p role="status" className="px-2 py-3 text-sm text-destructive">
                {"Couldn't search entities."}
              </p>
            ) : results.length === 0 ? (
              <p
                role="status"
                className="px-2 py-3 text-sm text-muted-foreground"
              >
                {isSearching
                  ? 'Searching…'
                  : `No matches for “${query.trim()}”.`}
              </p>
            ) : (
              <CommandGroup>
                {results.map((entity) => (
                  <CommandItem
                    key={entity.id}
                    value={entity.id}
                    onSelect={() => follow(entity)}
                  >
                    <span className="min-w-0 flex-1 truncate">
                      {entity.name}
                    </span>
                    {entity.rule && (
                      <span className="text-xs font-medium">
                        {ENTITY_RULE_TITLES[entity.rule]}
                      </span>
                    )}
                    <span className="text-xs text-muted-foreground">
                      {formatArticleCount(entity.article_count)}
                    </span>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
          </CommandList>
        )}
      </Command>
      {followFailedFor && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {`Couldn't follow ${followFailedFor}. Try again.`}
        </p>
      )}
    </div>
  )
}
