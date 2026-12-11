import type { LocationQuery } from 'vue-router'

/** Query keys that only open or close an overlay (the issue panel) on top of the page. */
export const OVERLAY_QUERY = ['issue'] as const

const without = (q: LocationQuery) => {
  const rest: Record<string, string> = {}
  for (const [k, v] of Object.entries(q)) if (!(OVERLAY_QUERY as readonly string[]).includes(k)) rest[k] = JSON.stringify(v)
  return rest
}

/**
 * True when a navigation stays on the same page and only opens, closes or switches an overlay, so the page behind it
 * should keep its scroll position.
 */
export function onlyOverlayChanged(to: { path: string; query: LocationQuery; hash: string }, from: { path: string; query: LocationQuery; hash: string }) {
  if (to.path !== from.path || to.hash !== from.hash) return false
  const a = without(to.query)
  const b = without(from.query)
  const keys = new Set([...Object.keys(a), ...Object.keys(b)])
  for (const k of keys) if (a[k] !== b[k]) return false
  return true
}
