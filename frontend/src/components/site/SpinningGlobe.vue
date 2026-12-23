<script setup lang="ts">
/** The landing page's globe on its own, for the sign-in and "not found" pages. Decorative; still with reduced motion. */
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { feature } from 'topojson-client'
import type { FeatureCollection } from 'geojson'
import { canAnimate } from '../descent/motion'
import { createGlobe } from '../descent/orbit'

/** Centre and radius as fractions of the box: x of the width, y of the height, r of the shorter side. */
const props = withDefaults(defineProps<{ x?: number; y?: number; r?: number }>(), { x: 0.5, y: 0.5, r: 0.36 })
const canvas = ref<HTMLCanvasElement | null>(null)
let frame = 0
let sized: ResizeObserver | undefined

onMounted(async () => {
  const el = canvas.value
  if (!el || typeof ResizeObserver === 'undefined') return
  const globe = createGlobe(el, [85.3875, 27.6806])
  let time = 0
  let last = performance.now()
  const paint = () =>
    globe.draw({
      x: el.clientWidth * props.x, y: el.clientHeight * props.y, r: Math.min(el.clientWidth, el.clientHeight) * props.r,
      lon: -110 + time * 8, tilt: -16, globe: 1, nepal: 1, satellites: 1, dusk: 0,
    }, time)
  const loop = (now: number) => {
    time += Math.min(0.05, (now - last) / 1000)
    last = now
    if (el.clientWidth) paint()
    frame = requestAnimationFrame(loop)
  }
  sized = new ResizeObserver(() => {
    globe.resize()
    paint()
  })
  sized.observe(el)
  if (canAnimate) frame = requestAnimationFrame(loop)
  try {
    const topology = await (await fetch('/countries-110m.json')).json()
    const countries = feature(topology, topology.objects.countries) as unknown as FeatureCollection
    globe.setMap(feature(topology, topology.objects.land), countries.features.find((f) => f.properties?.name === 'Nepal') ?? null)
    paint()
  } catch {
    /* an ocean world is fine */
  }
})
onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  sized?.disconnect()
})
</script>

<template>
  <canvas ref="canvas" class="absolute inset-0 h-full w-full" aria-hidden="true" />
</template>
