import { describe, expect, it } from 'vitest'
import { orbitPoint, turn } from '@/components/descent/orbit'

describe('landing globe', () => {
  it('turns to Nepal the short way round, however far the globe has spun', () => {
    expect(turn(10, 40)).toBe(30)
    expect(turn(350, 10)).toBe(20)
    expect(turn(10, 350)).toBe(-20)
    expect(turn(-725, 5)).toBe(10)
    for (let from = -1000; from <= 1000; from += 37) expect(Math.abs(turn(from, -84))).toBeLessThanOrEqual(180)
  })

  it('keeps every satellite at its orbit radius, passing in front of and behind the globe', () => {
    const depths: number[] = []
    for (let a = 0; a < 360; a += 15) {
      const [x, y, z] = orbitPoint({ a: 1.4, inc: 40, node: 25 }, a, -18)
      expect(Math.hypot(x, y, z)).toBeCloseTo(1.4)
      depths.push(z)
    }
    expect(Math.min(...depths)).toBeLessThan(0)
    expect(Math.max(...depths)).toBeGreaterThan(0)
  })
})
