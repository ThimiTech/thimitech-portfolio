import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { countdown, newYearAt } from '../components/newyear/when'

describe('New Year on Nepal’s clock', () => {
  it('turns over at 18:15 UTC on 31 December', () => {
    const before = newYearAt(Date.UTC(2026, 11, 31, 18, 14, 59))
    expect(before).toEqual({ year: 2027, here: false, midnight: Date.UTC(2026, 11, 31, 18, 15) })
    expect(newYearAt(Date.UTC(2026, 11, 31, 18, 15))).toMatchObject({ year: 2027, here: true })
    expect(newYearAt(Date.UTC(2027, 1, 10))).toMatchObject({ year: 2028, here: false })
  })
  it('splits the time left', () => {
    expect(countdown(((2 * 24 + 3) * 3600 + 4 * 60 + 5) * 1000).map((u) => u.value)).toEqual([2, 3, 4, 5])
    expect(countdown(-5000).map((u) => u.value)).toEqual([0, 0, 0, 0])
  })
})

describe('Season preference', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.resetModules()
  })
  afterEach(() => (document.documentElement.className = ''))
  const load = () => import('../components/winter/season')

  it('opens on New Year and remembers a change', async () => {
    const s = await load()
    expect(s.season.value).toBe('newyear')
    expect(document.documentElement.classList.contains('newyear')).toBe(true)
    s.setSeason('christmas')
    expect(localStorage.getItem('thimi.season')).toBe('christmas')
    vi.resetModules()
    expect((await load()).season.value).toBe('christmas')
  })
  it('stays off for someone who had switched Christmas off', async () => {
    localStorage.setItem('thimi.christmas', 'off')
    expect((await load()).season.value).toBe('none')
  })
})
