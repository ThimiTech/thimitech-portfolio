/** Fireworks on a canvas. Shells rise and burst on their own; `write` text is spelled out in sparks that stay lit. */
type Spark = { x: number; y: number; vx: number; vy: number; age: number; life: number; colour: string; drag: number; fall: number; size: number }
type Shell = { x: number; y: number; vy: number; top: number; colour: string; digit?: number }
type Light = { x: number; y: number; fromX: number; fromY: number; digit: number; colour: string; phase: number }

const COLOURS = ['#ffc94d', '#ff6b8a', '#ffe9b8', '#7fd4ff', '#c79bff', '#ff9d5c']
const DIGIT_COLOURS = ['#ffd978', '#ffc94d', '#fff1cf', '#ffb347']
const MAX_SPARKS = 900
const pick = <T>(list: readonly T[]) => list[Math.floor(Math.random() * list.length)]!
const between = (a: number, b: number) => a + Math.random() * (b - a)

export interface Options {
  text?: string
  /** Where the text goes, in fractions of the canvas: centre x, centre y and width. */
  place?: (w: number, h: number) => { x: number; y: number; w: number }
  /** The horizontal span, in fractions, that unprompted shells use. */
  span?: (w: number) => [number, number]
}

export function createFireworks(el: HTMLCanvasElement, options: Options = {}) {
  const c = el.getContext('2d')
  let w = 0
  let h = 0
  let sparks: Spark[] = []
  let shells: Shell[] = []
  let flashes: { x: number; y: number; age: number; colour: string }[] = []
  let lights: Light[] = []
  let stars: { x: number; y: number; r: number; a: number }[] = []
  const lit: number[] = [] // seconds since each digit burst; undefined until it does
  const queue: number[] = []
  let next = 1.8
  let time = 0
  let frame = 0
  let last = 0

  /** One soft dot per colour, drawn many times: far cheaper than a shadow on every spark. */
  const dots = new Map<string, HTMLCanvasElement>()
  function dot(colour: string) {
    let d = dots.get(colour)
    if (d) return d
    d = document.createElement('canvas')
    d.width = d.height = 32
    const g = d.getContext('2d')!
    const fill = g.createRadialGradient(16, 16, 0, 16, 16, 16)
    fill.addColorStop(0, '#fff')
    fill.addColorStop(0.2, colour)
    fill.addColorStop(0.4, `${colour}55`)
    fill.addColorStop(1, `${colour}00`)
    g.fillStyle = fill
    g.fillRect(0, 0, 32, 32)
    dots.set(colour, d)
    return d
  }

  /** Turn the text into points: draw it off screen, then keep the inked cells of a grid. */
  function spell() {
    lights = []
    if (!options.text || !options.place) return
    const at = options.place(w, h)
    const size = 200
    const ink = document.createElement('canvas')
    const g = ink.getContext('2d', { willReadFrequently: true })!
    const font = `700 ${size}px ${getComputedStyle(el).fontFamily}`
    g.font = font
    const widths = [...options.text].map((ch) => g.measureText(ch).width)
    const total = widths.reduce((a, b) => a + b, 0)
    ink.width = Math.ceil(total)
    ink.height = size
    g.font = font
    g.textBaseline = 'alphabetic'
    g.fillText(options.text, 0, size * 0.86)
    const { data } = g.getImageData(0, 0, ink.width, size)
    const scale = (at.w * w) / total
    const step = Math.max(5, 7.5 / scale) // about 7.5px apart on screen
    let start = 0
    widths.forEach((width, digit) => {
      const middle = start + width / 2
      for (let y = step / 2; y < size; y += step) {
        for (let x = start; x < start + width; x += step) {
          if ((data[(Math.floor(y) * ink.width + Math.floor(x)) * 4 + 3] ?? 0) < 130) continue
          lights.push({
            x: at.x * w + (x - total / 2) * scale + between(-2.4, 2.4),
            y: at.y * h + (y - size / 2) * scale + between(-2.4, 2.4),
            fromX: at.x * w + (middle - total / 2) * scale,
            fromY: at.y * h,
            digit,
            colour: pick(DIGIT_COLOURS),
            phase: Math.random() * 6.28,
          })
        }
      }
      start += width
    })
  }

  function resize() {
    const box = el.getBoundingClientRect()
    if (!c || !box.width || !box.height) return
    const ratio = Math.min(2, window.devicePixelRatio || 1)
    w = box.width
    h = box.height
    el.width = Math.round(w * ratio)
    el.height = Math.round(h * ratio)
    c.setTransform(ratio, 0, 0, ratio, 0, 0)
    stars = Array.from({ length: Math.round((w * h) / 9000) }, () => ({ x: Math.random() * w, y: Math.random() * h * 0.75, r: between(0.5, 1.4), a: between(0.25, 0.8) }))
    spell()
  }

  function burst(x: number, y: number, colour: string, scale = 1) {
    flashes.push({ x, y, age: 0, colour })
    const kind = Math.random()
    const second = pick(COLOURS)
    const n = Math.min(kind > 0.75 ? 46 : 84, MAX_SPARKS - sparks.length)
    const power = Math.min(w, h * 1.3) * 0.36 * scale
    const tilt = between(0.35, 0.9)
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + between(-0.04, 0.04)
      // A ring seen at an angle, a drooping willow, or a full ball of sparks.
      const speed = kind > 0.75 ? power : power * Math.sqrt(Math.random()) * 1.05
      const willow = kind < 0.25
      sparks.push({
        x, y,
        vx: Math.cos(a) * speed,
        vy: Math.sin(a) * speed * (kind > 0.75 ? tilt : 1),
        age: 0,
        life: willow ? between(1.8, 2.8) : between(1, 1.8),
        colour: willow ? '#ffd978' : i % 3 ? colour : second,
        drag: willow ? 1.7 : 2.1,
        fall: willow ? 75 : 46,
        size: between(5, 9),
      })
    }
  }

  function launch(x = between(...(options.span?.(w) ?? [0.1, 0.9])) * w, top = between(0.12, 0.42) * h) {
    if (shells.length < 12) shells.push({ x, y: h * 0.96, vy: -Math.max(280, (h * 0.96 - top) / 0.75), top, colour: pick(COLOURS) })
  }

  function step(dt: number) {
    time += dt
    // Open by lighting the digits one after another.
    if (lights.length && queue.length < options.text!.length && time > 0.25 + queue.length * 0.32) {
      const digit = queue.length
      queue.push(digit)
      const p = lights.find((l) => l.digit === digit)
      if (p) shells.push({ x: p.fromX, y: h * 0.96, vy: -(h * 0.96 - p.fromY) / 0.7, top: p.fromY, colour: '#ffd978', digit })
    }
    for (let i = 0; i < lit.length; i++) if (lit[i] !== undefined) lit[i]! += dt
    if ((next -= dt) < 0) {
      launch()
      next = between(0.6, 1.6)
    }
    shells = shells.filter((s) => {
      s.y += s.vy * dt
      if (s.y > s.top) return true
      if (s.digit === undefined) burst(s.x, s.top, s.colour)
      else {
        lit[s.digit] = 0
        flashes.push({ x: s.x, y: s.top, age: 0, colour: s.colour })
      }
      return false
    })
    sparks = sparks.filter((s) => {
      const slow = Math.exp(-s.drag * dt)
      s.vx *= slow
      s.vy = s.vy * slow + s.fall * dt
      s.x += s.vx * dt
      s.y += s.vy * dt
      return (s.age += dt) < s.life
    })
    flashes = flashes.filter((f) => (f.age += dt) < 0.6)
  }

  function draw() {
    if (!c) return
    c.globalCompositeOperation = 'source-over'
    c.globalAlpha = 1
    c.clearRect(0, 0, w, h)
    c.fillStyle = '#f3e6ff'
    for (const s of stars) {
      c.globalAlpha = s.a
      c.fillRect(s.x, s.y, s.r, s.r)
    }
    c.globalCompositeOperation = 'lighter'
    for (const f of flashes) {
      const r = Math.min(w, h) * 0.55
      const g = c.createRadialGradient(f.x, f.y, 0, f.x, f.y, r)
      g.addColorStop(0, `${f.colour}40`)
      g.addColorStop(1, `${f.colour}00`)
      c.globalAlpha = 1 - f.age / 0.6
      c.fillStyle = g
      c.fillRect(f.x - r, f.y - r, r * 2, r * 2)
    }
    c.lineCap = 'round'
    for (const s of shells) {
      const g = c.createLinearGradient(0, s.y, 0, s.y + 70)
      g.addColorStop(0, '#ffe9b8')
      g.addColorStop(1, '#ffb34700')
      c.globalAlpha = 0.9
      c.strokeStyle = g
      c.lineWidth = 2
      c.beginPath()
      c.moveTo(s.x, s.y)
      c.lineTo(s.x, s.y + 70)
      c.stroke()
    }
    c.lineWidth = 1.5
    for (const s of sparks) {
      const left = 1 - s.age / s.life
      c.globalAlpha = left * 0.75
      c.strokeStyle = s.colour
      c.beginPath()
      c.moveTo(s.x, s.y)
      c.lineTo(s.x - s.vx * 0.09, s.y - s.vy * 0.09)
      c.stroke()
      c.globalAlpha = Math.min(1, left * 1.6)
      c.drawImage(dot(s.colour), s.x - s.size / 2, s.y - s.size / 2, s.size, s.size)
    }
    for (const l of lights) {
      const age = lit[l.digit]
      if (age === undefined) continue
      const out = 1 - Math.pow(1 - Math.min(1, age / 0.9), 4)
      const x = l.fromX + (l.x - l.fromX) * out
      const y = l.fromY + (l.y - l.fromY) * out
      const size = 12.5 + Math.sin(time * 3 + l.phase) * 3.5
      c.globalAlpha = 0.78 + Math.sin(time * 2.3 + l.phase * 2) * 0.22
      c.drawImage(dot(l.colour), x - size / 2, y - size / 2, size, size)
    }
  }

  function loop(now: number) {
    frame = requestAnimationFrame(loop)
    const dt = Math.min(0.04, (now - last) / 1000)
    last = now
    step(dt)
    draw()
  }

  return {
    launch,
    resize() {
      resize()
      draw()
    },
    finale() {
      for (let i = 0; i < 12; i++) setTimeout(() => launch(), i * 180)
    },
    play() {
      cancelAnimationFrame(frame)
      last = performance.now()
      frame = requestAnimationFrame(loop)
    },
    stop: () => cancelAnimationFrame(frame),
    /** The finished picture without any movement: every digit lit and a few bursts hanging in the sky. */
    still() {
      cancelAnimationFrame(frame)
      if (!w) return
      ;[...(options.text ?? '')].forEach((_, i) => {
        queue[i] = i
        lit[i] = Math.max(lit[i] ?? 0, 2)
      })
      shells = []
      flashes = []
      sparks = []
      const [a, b] = options.span?.(w) ?? [0.1, 0.9]
      for (const [t, y] of [[0.08, 0.2], [0.55, 0.12], [0.95, 0.3]] as const) burst((a + (b - a) * t) * w, y * h, pick(COLOURS), 0.8)
      next = 9
      for (let i = 0; i < 24; i++) step(0.03)
      next = 1
      draw()
    },
  }
}
