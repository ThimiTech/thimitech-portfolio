<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api from '../../api/api'
import { canAnimate } from './motion'

/**
 * Services come from `/api/services/` (managed in the backend). Until they load, or if none are
 * published, the stack shows this default set, ordered the way a platform is built.
 */
const layers = ref([
  { title: 'Remote Sensing & Earth Observation', text: 'Satellite imagery and remote sensing to monitor environmental change, assess land use and support evidence-based planning at district and national scale.' },
  { title: 'WebGIS Development & Geospatial Solutions', text: 'Layers, imagery and field records become one map your team can search, filter and act on.' },
  { title: 'Mobile Application Development', text: 'From field data collection to offline mapping, apps that keep working where the signal does not.' },
  { title: 'Custom Software & Web Application Development', text: 'Secure, scalable software: the data model, the API and the interface your staff open every day.' },
  { title: 'Data Analytics & Business Intelligence', text: 'Dashboards and reporting that people actually open, and trust enough to decide with.' },
  { title: 'Real-World Problem Solving & Digital Innovation', text: 'We start from the decision you need to make, not from the tool.' },
])

const root = ref<HTMLElement | null>(null)
const active = ref(0)
let observer: IntersectionObserver | undefined

const POINTS = [[16, 20], [34, 12], [58, 18], [82, 10], [90, 40], [72, 34], [46, 38], [24, 46], [10, 82], [34, 88], [58, 80], [80, 72], [92, 90], [66, 58]] as const
const HEAT = ['#dbe7fd', '#b4cdfa', '#7ea6f3', '#4679e6', '#1d4fd7']

onMounted(() => {
  api
    .get<{ title: string; description: string }[]>('services/')
    .then(({ data }) => {
      if (!Array.isArray(data) || !data.length) return
      layers.value = data.slice(0, 7).map((s) => ({ title: s.title, text: s.description }))
    })
    .catch(() => undefined)
  if (!canAnimate || !root.value) return
  // The layer whose text is nearest the middle of the screen is the one lifted out of the stack.
  observer = new IntersectionObserver(
    (entries) => {
      for (const e of entries) if (e.isIntersecting) active.value = Number((e.target as HTMLElement).dataset.i)
    },
    { rootMargin: '-46% 0px -46% 0px' },
  )
  watch(layers, () => nextTick(() => {
    observer?.disconnect()
    root.value?.querySelectorAll('li').forEach((li) => observer?.observe(li))
  }), { immediate: true })
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <section id="services" ref="root" class="layers" :class="{ 'is-static': !canAnimate }" aria-labelledby="services-title">
    <div class="wrap">
      <h2 id="services-title">Every platform is a stack of layers.</h2>
      <div class="grid">
        <!-- One piece of ground, drawn six ways. The river runs through every sheet, so they line up. -->
        <div class="stage" aria-hidden="true">
          <div class="iso">
            <div v-for="(l, i) in layers" :key="l.title" class="plate" :class="{ on: active === i, below: i < active }" :style="{ '--i': i - (layers.length - 1) / 2 }">
              <svg viewBox="0 0 100 100">
                <template v-if="i % 6 === 0">
                  <rect width="100" height="100" fill="#2f6b57" />
                  <path d="M0 0h58L44 26 20 34 0 58z" fill="#48886a" /><path d="M100 40v60H52l10-30 22-8z" fill="#7da56a" /><path d="M66 0h34v26L78 34z" fill="#c9b878" />
                </template>
                <template v-else-if="i % 6 === 1">
                  <rect width="100" height="100" fill="#dfeafd" />
                  <path d="M0 58 20 34 44 26 58 0M44 26 62 70 52 100M62 70 84 62 100 40M20 34 14 0M62 70 0 84M84 62 100 88M58 0 78 34 100 26" fill="none" stroke="#1d4fd7" stroke-width="1.6" />
                </template>
                <template v-else-if="i % 6 === 2">
                  <rect width="100" height="100" fill="#ffffff" />
                  <g fill="#e09b1f"><circle v-for="[x, y] in POINTS" :key="`${x}-${y}`" :cx="x" :cy="y" r="2.6" /></g>
                </template>
                <template v-else-if="i % 6 === 3">
                  <rect width="100" height="100" fill="#c6d8f8" />
                  <path d="M0 22 100 48M30 0 12 100M70 0 56 100M0 74l100 14" fill="none" stroke="#fff" stroke-width="4" />
                  <path d="M36 14h12v10H36zM40 52h10v14H40zM74 14h14v12H74zM72 60h16v12H72zM6 40h10v12H6zM18 82h16v8H18z" fill="#36508a" />
                </template>
                <template v-else-if="i % 6 === 4">
                  <rect v-for="n in 25" :key="n" :x="((n - 1) % 5) * 20" :y="Math.floor((n - 1) / 5) * 20" width="20" height="20" :fill="HEAT[(n * 7 + Math.floor(n / 3)) % HEAT.length]" />
                </template>
                <template v-else>
                  <rect width="100" height="100" fill="#ffffff" />
                  <path d="M12 84 34 60 52 66 66 40" fill="none" stroke="#1d4fd7" stroke-width="3" stroke-dasharray="6 4" />
                  <circle cx="66" cy="40" r="17" fill="#e0204a" opacity="0.18" /><circle cx="66" cy="40" r="6" fill="#e0204a" />
                </template>
                <path d="M-4 66C22 58 30 80 50 62S74 22 104 18" fill="none" :stroke="i % 6 === 3 ? '#5c8dff' : '#3f8fe0'" stroke-width="4.5" />
              </svg>
            </div>
          </div>
        </div>

        <ol>
          <li v-for="(l, i) in layers" :key="l.title" :data-i="i" :class="{ on: active === i }">
            <h3>{{ l.title }}</h3>
            <p>{{ l.text }}</p>
          </li>
        </ol>
      </div>
    </div>
  </section>
</template>

<style scoped>
.layers {
  padding-block: clamp(80px, 12vw, 170px) clamp(48px, 7vw, 100px);
}
h2 {
  max-width: 12em;
  margin: 0;
}
.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: clamp(24px, 6vw, 96px);
}

/* Isometric stack: the sheets share one footprint and are pushed apart along Z. */
.stage {
  position: sticky;
  top: 0;
  display: grid;
  height: 100svh;
  place-items: center;
}
.iso {
  --size: clamp(210px, 22vw, 320px);
  --gap: clamp(38px, 4.4vw, 60px);
  position: relative;
  width: var(--size);
  height: var(--size);
  transform: rotateX(58deg) rotateZ(-45deg);
  transform-style: preserve-3d;
}
.plate {
  position: absolute;
  inset: 0;
  overflow: hidden;
  border-radius: 4px;
  transform: translateZ(calc(var(--gap) * var(--i)));
  opacity: 0.42;
  transition: transform 0.45s cubic-bezier(0.2, 0.8, 0.2, 1), opacity 0.3s ease;
}
.plate svg {
  display: block;
  width: 100%;
  height: 100%;
}
.plate.below {
  opacity: 0.88;
}
.plate.on {
  opacity: 1;
  transform: translateZ(calc(var(--gap) * var(--i))) translate(-9%, 9%);
}
.is-static .plate {
  opacity: 0.92;
  transform: translateZ(calc(var(--gap) * var(--i)));
}

ol {
  margin: 0;
  padding: 26svh 0 30svh;
  list-style: none;
}
li {
  padding-block: clamp(26px, 6svh, 56px);
  opacity: 0.62;
  transition: opacity 0.3s ease;
}
li.on,
.is-static li {
  opacity: 1;
}
h3 {
  margin: 0;
  font-size: clamp(24px, 2.4vw, 36px);
  line-height: 1.1;
  letter-spacing: -0.015em;
}
li p {
  max-width: 48ch;
  margin: 12px 0 0;
  font-size: 17px;
  line-height: 1.6;
  text-wrap: pretty;
  color: var(--dim);
}
.is-static ol {
  padding-block: 24px 0;
}
.is-static li {
  padding-block: 18px;
}
.is-static .stage {
  position: static;
  height: 560px;
}

@media (max-width: 860px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }
  /* The stack stays under the header while the text scrolls below it. */
  .stage,
  .is-static .stage {
    top: 60px;
    z-index: 1;
    height: 32svh;
    margin-inline: -20px;
    background: var(--bg);
  }
  .iso {
    --size: 118px;
    --gap: 21px;
  }
  ol {
    padding: 14px 0 12svh;
  }
  li {
    padding-block: 22px;
  }
}
</style>
