<script setup lang="ts">
import { christmas, newYear, season } from "../components/winter/season"
import NewYearHero from "../components/newyear/NewYearHero.vue"
import WinterHero from "../components/winter/WinterHero.vue"
/**
 * / — "The descent". The page is one continuous zoom: it opens in orbit and ends at
 * street level in Thimi. Scroll position is altitude; the instrument on the right reads it out,
 * and the page goes from night to daylight on the way down.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import '../assets/site.css'
import { canAnimate, gsap, ScrollTrigger } from '../components/descent/motion'
import SiteBar from '../components/site/SiteBar.vue'
import DescentHero from '../components/descent/DescentHero.vue'
import DescentLayers from '../components/descent/DescentLayers.vue'
import DescentWork from '../components/descent/DescentWork.vue'
import DescentGround from '../components/descent/DescentGround.vue'
import DescentContact from '../components/descent/DescentContact.vue'
import DescentFooter from '../components/descent/DescentFooter.vue'

// [element id, band name, altitude in metres where it starts]; each band ends at the next one's altitude.
// The first four are marks inside the opening scene (DescentHero); the rest are sections.
const BANDS = [
  ['home', 'Orbit', 705_000],
  ['about', 'Country', 400_000],
  ['valley', 'Valley', 12_000],
  ['thimi', 'Thimi', 1326],
  ['services', 'Services', 600],
  ['projects', 'Our work', 120],
  ['mission', 'Founder', 30],
  ['hiring', 'Careers', 2],
  ['contact', 'Ground', 1],
] as const

const root = ref<HTMLElement | null>(null)
const progress = ref(0)
const at = ref({ i: 0, t: 0 }) // which section is at mid-screen, and how far through it (0..1)

/** Find the section under the middle of the screen. A pinned section is measured by its spacer. */
function locate() {
  // A seasonal hero takes over #home; the descent itself then starts at #orbit.
  const idOf = (i: number) => (i || season.value === 'none' ? BANDS[i]![0] : 'orbit')
  const mid = window.innerHeight / 2
  for (let i = BANDS.length - 1; i >= 0; i--) {
    const el = document.getElementById(idOf(i))
    const box = (el?.parentElement?.classList.contains('pin-spacer') ? el.parentElement : el)?.getBoundingClientRect()
    // The page opens on the first band, so that one is measured from the top of the screen and starts at 0.
    const from = i ? mid : 0
    if (box && box.top <= from) return void (at.value = { i, t: Math.min(1, (from - box.top) / (box.height - mid + from)) })
  }
}

const band = computed(() => BANDS[at.value.i]![1])
const metres = computed(() => {
  const { i, t } = at.value
  const from = BANDS[i]![2]
  const to = BANDS[i + 1]?.[2]
  return to ? from * (to / from) ** t : from * (1 - t) // log scale on the way down, straight to zero at the end
})
const altitude = computed(() => {
  const m = metres.value
  if (m >= 10_000) return `${Math.round(m / 1000)} km`
  if (m >= 1000) return `${(m / 1000).toFixed(1)} km`
  return `${m < 10 ? m.toFixed(1) : Math.round(m)} m`
})

let ctx: gsap.Context | undefined
let observer: ResizeObserver | undefined
let settle: ReturnType<typeof setTimeout> | undefined

onMounted(() => {
  if (!canAnimate || !root.value) return
  ctx = gsap.context(() => {
    // Altitude starts where the descent does, below the New Year hero when there is one.
    const read = (self: ScrollTrigger) => {
      progress.value = self.progress
      locate()
    }
    ScrollTrigger.create({
      start: () => (newYear.value ? (document.getElementById('home')?.offsetHeight ?? 0) : 0),
      end: 'max',
      onUpdate: read,
      onRefresh: read,
    })
    // Daybreak: one number drives every colour on the page (--bg, --fg and the rest in assets/site.css).
    gsap.fromTo(root.value, { '--day': 0 }, {
      '--day': 1,
      ease: 'none',
      scrollTrigger: { trigger: '#mission', start: 'top 88%', end: 'top 30%', scrub: true },
    })
    // The footer is night again, so what floats over it is too.
    ScrollTrigger.create({ trigger: '.foot', start: 'top 64px', toggleClass: { targets: '.bar', className: 'night' } })
    ScrollTrigger.create({ trigger: '.foot', start: 'top 50%', toggleClass: { targets: '.hud', className: 'night' } })
  }, root.value)
  // Projects, people and roles load after first paint and change the page height.
  observer = new ResizeObserver(() => {
    clearTimeout(settle)
    settle = setTimeout(() => ScrollTrigger.refresh(), 200)
  })
  observer.observe(root.value)
})
onBeforeUnmount(() => {
  clearTimeout(settle)
  observer?.disconnect()
  ctx?.revert()
})
</script>

<template>
  <div ref="root" class="descent" :class="canAnimate ? 'has-hud' : 'is-static'">
    <a href="#main-content" class="skip">Skip to content</a>

    <SiteBar />

    <!-- The altimeter. Decorative: the same information is in each section's heading. -->
    <div v-if="canAnimate" v-show="!christmas && (!newYear || progress > 0)" class="hud" aria-hidden="true">
      <span class="reading" :style="{ top: `${progress * 100}%` }"><b>{{ altitude }}</b>{{ band }}</span>
    </div>

    <main id="main-content">
      <NewYearHero v-if="newYear" />
      <WinterHero v-else-if="christmas" />
      <DescentHero :key="season" />
      <DescentLayers />
      <DescentWork />
      <DescentGround />
      <DescentContact />
    </main>

    <DescentFooter />
  </div>
</template>

<style scoped>
/* A rail you fall down: the reading is your height above Thimi. */
.hud {
  position: fixed;
  top: 24svh;
  right: 28px;
  z-index: 40;
  width: 2px;
  height: 52svh;
  border-radius: 2px;
  background: color-mix(in oklab, var(--fg) 22%, transparent);
  color: var(--fg);
  pointer-events: none;
}
.reading {
  position: absolute;
  right: 12px;
  display: grid;
  translate: 0 -50%;
  font-size: 13px;
  line-height: 1.3;
  text-align: right;
  white-space: nowrap;
  color: var(--dim);
}
.reading b {
  font-size: 17px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--fg);
}
.reading::after {
  content: '';
  position: absolute;
  top: 50%;
  right: -16px;
  width: 10px;
  height: 10px;
  translate: 0 -50%;
  border-radius: 50%;
  background: var(--home);
}
@media (max-width: 1100px) {
  .hud {
    display: none;
  }
}
</style>
