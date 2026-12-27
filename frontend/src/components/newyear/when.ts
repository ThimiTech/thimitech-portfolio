/** New Year on Nepal's clock (UTC+5:45), whatever the visitor's own time zone. */
const NEPAL = 345 * 60_000

export function newYearAt(now: number) {
  const nepal = new Date(now + NEPAL)
  const here = nepal.getUTCMonth() === 0 // all January is still "happy new year"
  const year = nepal.getUTCFullYear() + (here ? 0 : 1)
  return { year, here, midnight: Date.UTC(year, 0, 1) - NEPAL }
}

export function countdown(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000))
  return [
    { label: 'days', value: Math.floor(s / 86_400) },
    { label: 'hours', value: Math.floor(s / 3600) % 24 },
    { label: 'minutes', value: Math.floor(s / 60) % 60 },
    { label: 'seconds', value: s % 60 },
  ]
}
