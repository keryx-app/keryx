import { useEffect, useState } from 'react'

// The latest value once it has stopped changing for delayMs. Used to wait
// for the reader to pause typing before searching.
export const useDebouncedValue = <T>(value: T, delayMs: number): T => {
  const [debounced, setDebounced] = useState(value)

  useEffect(() => {
    const timeout = setTimeout(() => setDebounced(value), delayMs)
    return () => clearTimeout(timeout)
  }, [value, delayMs])

  return debounced
}
