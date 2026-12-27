<script setup lang="ts">
import { christmas, season } from "../winter/season"
/**
 * Orbit to Thimi in one shot. At the top of the page the globe turns freely with satellites going round it
 * (`orbit.ts`, a canvas). The first scroll swings it round to face Nepal; from there the globe and the country
 * map (SVG) are the same orthographic drawing, only ever scaled about the Thimi pin, so nothing cuts on the way down.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { geoOrthographic, geoPath } from 'd3-geo'
import { feature } from 'topojson-client'
import type { Feature, FeatureCollection } from 'geojson'
import { canAnimate, gsap } from './motion'
import { createGlobe, turn } from './orbit'
import { useSite } from './site'

const CENTRE: [number, number] = [500, 280]
const RADIUS = 7000 // globe radius in viewBox units at zoom 1, where Nepal fills the frame
const FACE: [number, number] = [-84.12, -28.39] // the rotation that faces Nepal
const PIN: [number, number] = [85.3875, 27.6806] // Madhyapur Thimi
const K_VALLEY = 3.4
const K_TOWN = 12
const TILT = -16 // how far the pole leans towards us in orbit
const SPIN = 8 // degrees a second

const face = () => geoOrthographic().rotate(FACE).scale(RADIUS).translate(CENTRE).clipAngle(90)
const [px, py] = face()(PIN) as [number, number]

// Wide screens leave empty map space on the left for the copy.
const wide = typeof window.matchMedia === 'function' && window.matchMedia('(min-width: 761px)').matches
const box = wide ? { x: -330, y: 0, w: 1330, h: 560 } : { x: 0, y: 0, w: 1000, h: 560 }
const K0 = wide ? 0.0415 : 0.052 // opening zoom: the whole globe in view

const districts = ref<{ name: string; d: string }[]>([])
const root = ref<HTMLElement | null>(null)
const svg = ref<SVGSVGElement | null>(null)
const world = ref<SVGGElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)
const paused = ref(false)
let ctx: gsap.Context | undefined

const { site } = useSite()
const facts = computed(() => {
  const s = site.value.stats
  return [
    { value: site.value.founded.slice(0, 4), label: 'Founded' },
    ...(s ? [
      { value: String(s.people), label: s.people === 1 ? 'Person' : 'People' },
      { value: String(s.projects), label: s.projects === 1 ? 'Case study' : 'Case studies' },
      { value: String(s.open_roles), label: s.open_roles === 1 ? 'Open role' : 'Open roles' },
    ] : []),
  ]
})

const clamp01 = (n: number) => Math.min(1, Math.max(0, n))
const camera = { z: Math.log(K0), lock: 0 } // z on a log scale, so equal scroll feels like equal descent

/** Everything the SVG needs from the camera. */
function draw() {
  const k = Math.exp(camera.z)
  world.value?.setAttribute('transform', `matrix(${k} 0 0 ${k} ${px * (1 - k)} ${py * (1 - k)})`)
  // Nepal is one lit shape until the globe has stopped turning; then its districts resolve on the way in.
  const style = root.value?.style
  style?.setProperty('--near', String(clamp01((camera.lock - 0.86) / 0.14)))
  style?.setProperty('--detail', String(clamp01((camera.z - Math.log(0.16)) / Math.log(4.5))))
}

/** The globe's own clock: it turns only while it is on screen, unpaused and not yet locked on Nepal. */
function startGlobe(el: HTMLCanvasElement, stage: HTMLElement) {
  const globe = createGlobe(el, PIN)
  let map = { s: 1, x: 0, y: 0 } // viewBox units to canvas pixels
  let lon = FACE[0] - 48 // open with Asia coming into view
  let time = 0
  let last = 0
  let frame = 0
  let seen = true
  let blank = false

  const measure = () => {
    globe.resize()
    const [a, b] = [svg.value!.getBoundingClientRect(), el.getBoundingClientRect()]
    const s = Math.min(a.width / box.w, a.height / box.h)
    map = { s, x: a.left - b.left + (a.width - box.w * s) / 2 - box.x * s, y: a.top - b.top + (a.height - box.h * s) / 2 - box.y * s }
    blank = false
  }
  const loop = (now: number) => {
    frame = requestAnimationFrame(loop)
    const dt = Math.min(0.05, (now - last) / 1000)
    last = now
    const k = Math.exp(camera.z)
    const visible = 1 - clamp01((camera.z - Math.log(0.3)) / -Math.log(0.3))
    if (!visible && blank) return
    if (!paused.value) {
      time += dt
      if (camera.lock === 0) lon += SPIN * dt
    }
    const { lock } = camera
    globe.draw({
      x: map.x + map.s * (CENTRE[0] * k + px * (1 - k)),
      y: map.y + map.s * (CENTRE[1] * k + py * (1 - k)),
      r: RADIUS * k * map.s,
      lon: lon + turn(lon, FACE[0]) * lock,
      tilt: TILT + (FACE[1] - TILT) * lock,
      globe: visible,
      nepal: 1 - clamp01((k - 0.12) / 0.06),
      dusk: clamp01((k - 0.06) / 0.09) * 0.82,
      satellites: 1 - clamp01((k - K0 * 1.6) / 0.1),
    }, time)
    blank = !visible
  }
  const run = () => {
    cancelAnimationFrame(frame)
    if (!seen || document.hidden) return
    last = performance.now()
    frame = requestAnimationFrame(loop)
  }
  const sized = new ResizeObserver(measure)
  const watched = new IntersectionObserver(([e]) => {
    seen = !!e?.isIntersecting
    run()
  })
  sized.observe(stage)
  watched.observe(stage)
  document.addEventListener('visibilitychange', run)
  measure()
  run()
  return {
    setMap: globe.setMap,
    stop() {
      cancelAnimationFrame(frame)
      sized.disconnect()
      watched.disconnect()
      document.removeEventListener('visibilitychange', run)
    },
  }
}
let globe: ReturnType<typeof startGlobe> | undefined

onMounted(async () => {
  if (canAnimate && root.value && canvas.value) {
    globe = startGlobe(canvas.value, canvas.value.parentElement!)
    ctx = gsap.context(() => {
      gsap.from('.copy > *', { autoAlpha: 0, y: 14, duration: 0.7, ease: 'power3.out', stagger: 0.09, delay: 0.15 })

      const caps = gsap.utils.toArray<HTMLElement>('.cap')
      const show = { autoAlpha: 1, y: 0, duration: 0.05 }
      const hide = { autoAlpha: 0, y: -24, duration: 0.04 }
      // Positions are fractions of the scene's scroll; the altimeter marks in the template follow them.
      gsap
        .timeline({
          defaults: { ease: 'none' },
          onUpdate: draw,
          scrollTrigger: { trigger: root.value, start: 'top top', end: 'bottom bottom', scrub: 0.7 },
        })
        .fromTo('.copy', { autoAlpha: 1, yPercent: 0 }, { autoAlpha: 0, yPercent: -16, duration: 0.09, immediateRender: false }, 0)
        .fromTo('.hint', { autoAlpha: 1 }, { autoAlpha: 0, duration: 0.04, immediateRender: false }, 0)
        .to(camera, { lock: 1, duration: 0.11, ease: 'power2.inOut' }, 0)
        .to(camera, { z: 0, duration: 0.27, ease: 'power1.inOut' }, 0.01)
        .fromTo(caps[0]!, { autoAlpha: 0, y: 24 }, show, 0.27)
        .to(caps[0]!, hide, 0.44)
        .to(camera, { z: Math.log(K_VALLEY), duration: 0.14, ease: 'power1.inOut' }, 0.44)
        .fromTo(caps[1]!, { autoAlpha: 0, y: 24 }, show, 0.55)
        .to(caps[1]!, hide, 0.69)
        .to(camera, { z: Math.log(K_TOWN), duration: 0.15, ease: 'power1.inOut' }, 0.69)
        .fromTo(caps[2]!, { autoAlpha: 0, y: 24 }, show, 0.81)
        .fromTo('.pin-label', { autoAlpha: 0, x: -8 }, { autoAlpha: 1, x: 0, duration: 0.05 }, 0.81)
        .to({}, { duration: 0.14 }, 0.86)
      draw()
    }, root.value)
  }
  const json = async (url: string) => (await fetch(url)).json()
  // The pin and the captions still tell the story if either drawing fails to load.
  json('/nepal-districts.geojson')
    .then((data: FeatureCollection) => {
      const path = geoPath(face())
      districts.value = data.features.map((f: Feature) => ({ name: String(f.properties?.name ?? ''), d: path(f) ?? '' }))
    })
    .catch(() => undefined)
  if (canAnimate) {
    json('/countries-110m.json')
      .then((topology) => {
        const countries = feature(topology, topology.objects.countries) as unknown as FeatureCollection
        globe?.setMap(feature(topology, topology.objects.land), countries.features.find((f) => f.properties?.name === 'Nepal') ?? null)
      })
      .catch(() => undefined)
  }
})
onBeforeUnmount(() => {
  globe?.stop()
  ctx?.revert()
})
</script>

<template>
  <section ref="root" class="scene" :class="{ 'is-static': !canAnimate }" aria-labelledby="home-title">
    <!-- What the altimeter measures: one mark per band of the descent. -->
    <span :id="season === 'none' ? 'home' : 'orbit'" class="mark" style="top: 0; height: 174svh" />
    <span id="about" class="mark" style="top: 174svh; height: 129svh" />
    <span id="valley" class="mark" style="top: 303svh; height: 120svh" />
    <span id="thimi" class="mark" style="top: 423svh; bottom: 0" />

    <div class="stage">
      <canvas v-if="canAnimate" ref="canvas" class="globe" aria-hidden="true" />

      <svg ref="svg" class="map" :viewBox="`${box.x} ${box.y} ${box.w} ${box.h}`" preserveAspectRatio="xMidYMid meet" role="img" aria-label="A turning globe with satellites in orbit, zooming in to Nepal's districts with Thimi marked in the Kathmandu valley">
        <g ref="world" class="country">
          <path v-for="d in districts" :key="d.name" :d="d.d" :class="{ home: d.name === 'Bhaktapur' }" />
        </g>
        <g :transform="`translate(${px} ${py})`" class="pin">
          <circle r="16" class="pulse" />
          <circle r="5" class="dot" />
          <text x="16" y="5" class="pin-label">Thimi</text>
        </g>
      </svg>

      <div class="copy wrap">
        <template v-if="christmas"><h2 id="home-title">Based in Thimi, Nepal.</h2><p class="lede">Scroll from orbit to our home in the Kathmandu Valley.</p></template>
        <template v-else>
        <!-- The New Year hero above holds the page's h1; everything else here is the same with or without it. -->
        <component :is="season === 'none' ? 'h1' : 'h2'" id="home-title" class="title">From place to possibility.</component>
        <p class="lede">We build custom GIS software that helps teams collect field data, catch errors and turn survey results into working maps.</p>
        <div class="cta">
          <RouterLink to="/#projects" class="btn btn-solid">Explore our work</RouterLink>
          <RouterLink to="/#contact" class="btn">Start a project</RouterLink>
        </div>
        </template>
      </div>

      <div class="caps wrap">
        <div class="cap">
          <h2>Seventy-seven districts. We map them for a living.</h2>
          <p>
            We started as two people mapping flood risk for a local ward office. Today we build web
            platforms for municipalities, tourism boards and startups that need their data on a map,
            not in a spreadsheet.
          </p>
        </div>
        <div class="cap">
          <h2>One valley, every layer of the stack.</h2>
          <p>
            One team covers it all: GIS analysts who verify the data, engineers who build the
            pipelines, and designers who make the result readable at first glance.
          </p>
        </div>
        <div class="cap">
          <h2>One town. Thimi.</h2>
          <p>Small teams, two-week cycles, and every client in the room while the map is still being drawn.</p>
          <dl class="facts">
            <div v-for="f in facts" :key="f.label">
              <dt>{{ f.label }}</dt>
              <dd>{{ f.value }}</dd>
            </div>
          </dl>
        </div>
      </div>

      <div v-if="canAnimate" class="hint wrap">
        <span aria-hidden="true">Scroll to land in Nepal</span>
        <button type="button" :aria-pressed="paused" @click="paused = !paused">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" aria-hidden="true"><path :d="paused ? 'M7 4v16l13-8z' : 'M6 4h4v16H6zM14 4h4v16h-4z'" /></svg>
          {{ paused ? 'Play' : 'Pause' }}
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.scene {
  --near: 1;
  --detail: 1;
  position: relative;
  height: 560svh; /* one screen of stage + 460svh of descent; the marks above assume this */
}
.scene:not(.is-static) {
  --near: 0;
}
.mark {
  position: absolute;
  left: 0;
  width: 1px;
  pointer-events: none;
}
.stage {
  position: sticky;
  top: 0;
  display: grid;
  height: 100svh;
  min-height: 560px;
  overflow: hidden;
}
.stage > * {
  grid-area: 1 / 1;
}
.globe {
  width: 100%;
  height: 100%;
}

.map {
  width: 100%;
  height: 100%;
}
.map path {
  vector-effect: non-scaling-stroke;
}
.country,
.pin {
  opacity: var(--near);
}
.country path {
  fill: color-mix(in oklab, #e0204a calc((1 - var(--detail)) * 100%), #1b3480);
  stroke: rgb(169 198 255 / calc(var(--detail) * 0.6));
  stroke-width: 0.9;
}
.country path.home {
  fill: color-mix(in oklab, #e0204a calc((1 - var(--detail) * 0.55) * 100%), #1b3480);
  stroke: #ff6a86;
}
.dot {
  fill: #fff;
  stroke: #e0204a;
  stroke-width: 3;
}
.pulse {
  fill: none;
  stroke: #ff6a86;
  stroke-width: 1.5;
  transform-box: fill-box;
  transform-origin: center;
  animation: ping 2.4s ease-out infinite;
}
.pin-label {
  fill: #fff;
  font: 600 17px var(--font-body);
}
@keyframes ping {
  from {
    transform: scale(0.3);
    opacity: 0.9;
  }
  to {
    transform: scale(1.5);
    opacity: 0;
  }
}

.copy {
  z-index: 1;
  align-self: center;
  padding-block: 88px 6svh;
}
.title {
  max-width: 6.6em;
  margin: 0;
  font-family: var(--font-headline);
  font-size: clamp(48px, 6.7vw, 108px);
  font-weight: 700;
  line-height: 0.92;
  letter-spacing: -0.035em;
  text-wrap: balance;
}
.lede {
  max-width: 38ch;
  margin: clamp(16px, 2vw, 28px) 0 0;
  font-size: clamp(17px, 1.45vw, 21px);
  line-height: 1.5;
  text-wrap: pretty;
  color: var(--dim);
}
.cta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: clamp(22px, 2.4vw, 36px);
}
.hint {
  z-index: 1;
  display: flex;
  place-self: end center;
  align-items: center;
  gap: 14px;
  margin-bottom: 18px;
  font-size: 14px;
  color: var(--dim);
}
.hint button {
  display: inline-flex;
  min-height: 36px;
  align-items: center;
  gap: 7px;
  padding: 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
  background: none;
  font: inherit;
  color: var(--fg);
  cursor: pointer;
}

.caps {
  z-index: 1;
  display: grid;
  align-self: end;
  padding-bottom: clamp(36px, 10svh, 110px);
  pointer-events: none;
}
/* One grid cell: the three captions sit on top of each other and take turns. */
.cap {
  grid-area: 1 / 1;
  align-self: end;
  max-width: 500px;
}
.scene:not(.is-static) .cap {
  visibility: hidden; /* until the timeline brings each one in */
}
.cap h2 {
  margin: 0 0 14px;
  font-size: clamp(34px, 4.2vw, 64px);
}
.cap p {
  max-width: 46ch;
  margin: 0;
  font-size: clamp(16px, 1.2vw, 18px);
  line-height: 1.55;
  text-wrap: pretty;
  color: var(--dim);
}
.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 34px;
  margin: 24px 0 0;
}
.facts > div {
  display: flex;
  flex-direction: column-reverse;
}
.facts dt {
  font-size: 14px;
  color: var(--dim);
}
.facts dd {
  margin: 0;
  font-family: var(--font-headline);
  font-size: clamp(26px, 2.4vw, 36px);
  font-weight: 700;
  line-height: 1.1;
}

@media (min-width: 761px) {
  /* The country sits on the right; its western edge gives way to the captions. */
  .scene:not(.is-static) .map {
    -webkit-mask-image: linear-gradient(to right, transparent 6%, #000 46%);
    mask-image: linear-gradient(to right, transparent 6%, #000 46%);
  }
}

/* No scroll animation: the title, the map of Nepal and the three captions, one after another. */
.is-static {
  height: auto;
  padding-block: 120px 96px;
}
.is-static .stage {
  position: static;
  display: flex;
  flex-direction: column;
  height: auto;
  min-height: 0;
}
.is-static .copy {
  order: -1; /* the map is drawn first so the copy can sit over it; here it reads title, map, captions */
  padding-block: 0 56px;
}
.is-static .caps {
  align-self: auto;
}
.is-static .map {
  height: auto;
}
.is-static .cap {
  grid-area: auto;
  margin-top: 56px;
}

@media (max-width: 760px) {
  .map {
    align-self: start;
    height: 46svh;
    margin-top: 8svh;
  }
  .copy {
    align-self: end;
    padding-bottom: 11svh;
  }
  .cta .btn {
    flex: 1 1 auto;
  }
}
@media (prefers-reduced-motion: reduce) {
  .pulse {
    animation: none;
  }
}
</style>
