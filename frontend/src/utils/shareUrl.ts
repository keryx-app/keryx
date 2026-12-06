/** The link a reader shares for a story: the backend's share page, which
 * carries the link-preview tags messaging apps read and then redirects to
 * `/stories/{id}` (KER-277). */
export const storyShareUrl = (
  storyId: string,
  origin: string = window.location.origin,
): string => `${origin}/s/${encodeURIComponent(storyId)}`
