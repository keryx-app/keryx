export const browserTimezone = (): string =>
  Intl.DateTimeFormat().resolvedOptions().timeZone

/** Every IANA timezone the runtime knows, sorted. `include` (e.g. a stored
 * or browser timezone such as "UTC" that some runtimes leave out) is added
 * when missing, so the current value is always selectable. */
export const listTimezones = (include?: string): string[] => {
  const zones = new Set(Intl.supportedValuesOf('timeZone'))
  if (include) zones.add(include)
  return [...zones].sort()
}
