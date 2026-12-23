/**
 * The view from orbit, drawn on a canvas: a turning globe with satellites going round it.
 * The landing hero owns the camera (`View`); this file only draws whatever the camera says.
 */
import { geoGraticule10, geoOrthographic, geoPath } from 'd3-geo'
import type { GeoPermissibleObjects } from 'd3-geo'

const RAD = Math.PI / 180

export interface View {
  /** Globe centre and radius in canvas pixels. */
  x: number
  y: number
  r: number
  /** What the camera faces, as a d3 rotation. */
  lon: number
  tilt: number
  /** 1 in orbit, 0 once the country map has taken over. */
  globe: number
  /** Nepal and its pin on the globe; the country map draws its own. */
  nepal: number
  satellites: number
  /** Night falling over the globe as we drop towards the country, 0 to 1. */
  dusk: number
}

interface Satellite {
  /** Orbit radius in globe radii, inclination and node in degrees, seconds per turn. */
  a: number
  inc: number
  node: number
  period: number
  phase: number
  size: number
  /** Draws the strip of ground it is imaging. */
  imaging?: boolean
}
const SATELLITES: Satellite[] = [
  { a: 1.2, inc: 64, node: 24, period: 21, phase: 200, size: 1.15, imaging: true },
  { a: 1.36, inc: -34, node: -40, period: 28, phase: 150, size: 1 },
  { a: 1.52, inc: 14, node: 70, period: 37, phase: 215, size: 0.9 },
  { a: 1.3, inc: 82, node: 100, period: 25, phase: 10, size: 0.8 },
]
const TRAIL = 26 // segments, 3 degrees each

type P3 = [number, number, number]

/** Where a satellite is, in globe radii: x right, y up, z towards the viewer. */
export function orbitPoint(s: Pick<Satellite, 'a' | 'inc' | 'node'>, angle: number, tilt: number): P3 {
  const t = angle * RAD
  const i = s.inc * RAD
  const n = s.node * RAD
  const v = -tilt * RAD
  const x0 = Math.cos(t) * s.a
  const y0 = Math.sin(t) * Math.sin(i) * s.a
  const z0 = Math.sin(t) * Math.cos(i) * s.a
  const x = x0 * Math.cos(n) + z0 * Math.sin(n)
  const z = -x0 * Math.sin(n) + z0 * Math.cos(n)
  return [x, y0 * Math.cos(v) - z * Math.sin(v), y0 * Math.sin(v) + z * Math.cos(v)]
}

/** The short way round from one longitude to another, in degrees. */
export const turn = (from: number, to: number) => ((((to - from) % 360) + 540) % 360) - 180

const STARS = Array.from({ length: 190 }, (_, i) => {
  const rnd = (n: number) => Math.abs(Math.sin(i * 127.1 + n * 311.7) * 43758.5453) % 1
  return { x: rnd(1), y: rnd(2), size: 0.5 + rnd(3) ** 3 * 1.3, a: 0.2 + rnd(4) * 0.65 }
})

export function createGlobe(canvas: HTMLCanvasElement, pin: [number, number]) {
  const ctx = canvas.getContext('2d')
  const projection = geoOrthographic().clipAngle(90)
  const path = geoPath(projection, ctx)
  const graticule = geoGraticule10()
  let land: GeoPermissibleObjects | null = null
  let nepal: GeoPermissibleObjects | null = null
  let w = 0
  let h = 0

  function resize() {
    const dpr = Math.min(2, window.devicePixelRatio || 1)
    w = canvas.clientWidth
    h = canvas.clientHeight
    canvas.width = Math.round(w * dpr)
    canvas.height = Math.round(h * dpr)
    ctx?.setTransform(dpr, 0, 0, dpr, 0, 0)
  }

  function fill(shape: GeoPermissibleObjects, style: string | CanvasGradient) {
    ctx!.beginPath()
    path(shape)
    ctx!.fillStyle = style
    ctx!.fill()
  }

  /** Sunlight from the upper left, the same on sea and land. */
  function lit(v: View, stops: [number, string][]) {
    const g = ctx!.createRadialGradient(v.x - v.r * 0.42, v.y - v.r * 0.45, 0, v.x - v.r * 0.3, v.y - v.r * 0.32, v.r * 1.42)
    for (const [at, colour] of stops) g.addColorStop(at, colour)
    return g
  }

  function trail(s: Satellite, angle: number, v: View, front: boolean) {
    const c = ctx!
    let prev = orbitPoint(s, angle, v.tilt)
    for (let j = 1; j <= TRAIL; j++) {
      const next = orbitPoint(s, angle - j * 3, v.tilt)
      if (next[2] >= 0 === front) {
        c.globalAlpha = v.satellites * 0.75 * (1 - j / TRAIL) ** 1.4
        c.beginPath()
        c.moveTo(v.x + prev[0] * v.r, v.y - prev[1] * v.r)
        c.lineTo(v.x + next[0] * v.r, v.y - next[1] * v.r)
        c.stroke()
      }
      prev = next
    }
  }

  function craft(s: Satellite, p: P3, v: View, time: number) {
    const c = ctx!
    const u = s.size * Math.min(1.7, Math.max(1.1, v.r / 210)) * (1 + p[2] * 0.22)
    c.save()
    c.globalAlpha = v.satellites * (p[2] < 0 ? 0.75 : 1)
    c.translate(v.x + p[0] * v.r, v.y - p[1] * v.r)
    c.rotate(time * 0.35 + s.phase)
    // Rolling about its long axis: the panels turn edge-on and back.
    const roll = 0.3 + 0.7 * Math.abs(Math.cos(time * 0.9 + s.phase))
    for (const side of [-1, 1]) {
      c.fillStyle = '#5c8dff'
      c.fillRect(side > 0 ? 4 * u : -17 * u, -4 * u * roll, 13 * u, 8 * u * roll)
      c.fillStyle = '#c9dcff'
      for (let i = 0; i < 4; i++) c.fillRect((side > 0 ? 4 : -17) * u + (i * 13 * u) / 4, -4 * u * roll, 0.7 * u, 8 * u * roll)
    }
    c.fillStyle = '#c9dcff'
    c.fillRect(-4 * u, -0.6 * u, 8 * u, 1.2 * u)
    c.fillStyle = '#ffffff'
    c.fillRect(-2.6 * u, -4 * u, 5.2 * u, 8 * u)
    c.strokeStyle = '#ffffff'
    c.lineWidth = 1.1 * u
    c.beginPath()
    c.arc(0, -7 * u, 2.8 * u, 0.15 * Math.PI, 0.85 * Math.PI)
    c.stroke()
    c.restore()
  }

  function swath(p: P3, v: View) {
    const c = ctx!
    const len = Math.hypot(...p)
    const [gx, gy] = [v.x + (p[0] / len) * v.r, v.y - (p[1] / len) * v.r]
    const [sx, sy] = [v.x + p[0] * v.r, v.y - p[1] * v.r]
    c.globalAlpha = v.satellites * Math.min(1, p[2] * 2.5)
    c.fillStyle = 'rgb(214 230 255 / 0.3)'
    c.strokeStyle = 'rgb(235 243 255 / 0.85)'
    c.lineWidth = 1
    const half = v.r * 0.085
    c.beginPath()
    c.moveTo(sx, sy)
    c.lineTo(gx - half, gy)
    c.lineTo(gx + half, gy)
    c.closePath()
    c.fill()
    c.beginPath()
    c.ellipse(gx, gy, half, half * 0.45, 0, 0, Math.PI * 2)
    c.fill()
    c.stroke()
  }

  /** `time` is in seconds and stops while the scene is paused. */
  function draw(v: View, time: number) {
    if (!ctx) return
    const c = ctx
    c.clearRect(0, 0, w, h)
    if (v.globe <= 0) return

    c.fillStyle = '#ffffff'
    for (const s of STARS) {
      c.globalAlpha = s.a * v.satellites
      c.fillRect(s.x * w, s.y * h, s.size, s.size)
    }

    const sats = v.satellites > 0.01 ? SATELLITES.map((s) => ({ s, angle: s.phase + (time / s.period) * 360 })) : []
    const placed = sats.map(({ s, angle }) => ({ s, angle, p: orbitPoint(s, angle, v.tilt) }))
    c.lineWidth = 1.4
    c.strokeStyle = '#a9c6ff'
    for (const o of placed) trail(o.s, o.angle, v, false)
    for (const o of placed) if (o.p[2] < 0) craft(o.s, o.p, v, time)

    c.globalAlpha = v.globe
    const air = c.createRadialGradient(v.x, v.y, v.r * 0.97, v.x, v.y, v.r * 1.17)
    air.addColorStop(0, 'rgb(122 170 255 / 0.6)')
    air.addColorStop(0.3, 'rgb(88 140 255 / 0.22)')
    air.addColorStop(1, 'rgb(60 110 255 / 0)')
    c.fillStyle = air
    c.beginPath()
    c.arc(v.x, v.y, v.r * 1.17, 0, Math.PI * 2)
    c.fill()

    c.beginPath()
    c.arc(v.x, v.y, v.r, 0, Math.PI * 2)
    c.fillStyle = lit(v, [[0, '#4a82ee'], [0.42, '#2356c4'], [0.76, '#123281'], [1, '#0b1f5c']])
    c.fill()

    projection.rotate([v.lon, v.tilt]).scale(v.r).translate([v.x, v.y]).precision(v.r > 900 ? 1.4 : 0.6)
    c.beginPath()
    path(graticule)
    c.strokeStyle = 'rgb(214 230 255 / 0.13)'
    c.lineWidth = 0.8
    c.stroke()
    if (land) fill(land, lit(v, [[0, '#ffffff'], [0.42, '#cfe0fb'], [0.76, '#7f9fdb'], [1, '#4465ac']]))
    if (v.dusk > 0) {
      c.globalAlpha = v.globe * v.dusk
      c.fillStyle = '#0f2263'
      c.beginPath()
      c.arc(v.x, v.y, v.r, 0, Math.PI * 2)
      c.fill()
      c.globalAlpha = v.globe
    }
    if (nepal && v.nepal > 0) {
      c.globalAlpha = v.globe * v.nepal
      fill(nepal, '#e0204a')
      const facing = projection(pin)
      const dist = Math.cos(pin[1] * RAD) * Math.cos((pin[0] + v.lon) * RAD) // roughly: is it on our side?
      if (facing && dist > 0.12) {
        const beat = (time * 0.45) % 1
        c.strokeStyle = '#ff4d70'
        c.lineWidth = 2
        c.globalAlpha = v.globe * v.nepal * (1 - beat)
        c.beginPath()
        c.arc(facing[0], facing[1], 5 + beat * 20, 0, Math.PI * 2)
        c.stroke()
      }
    }

    c.lineWidth = 1.8
    c.strokeStyle = '#eef4ff'
    for (const o of placed) trail(o.s, o.angle, v, true)
    for (const o of placed) {
      if (o.p[2] < 0) continue
      if (o.s.imaging) swath(o.p, v)
      craft(o.s, o.p, v, time)
    }
    c.globalAlpha = 1
  }

  return {
    resize,
    draw,
    setMap(l: GeoPermissibleObjects, n: GeoPermissibleObjects | null) {
      land = l
      nepal = n
    },
  }
}
