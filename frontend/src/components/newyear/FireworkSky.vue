<script setup lang="ts">
/** The night scene shared by the landing hero and the sign-in page: fireworks between the Himalaya and the town. */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { canAnimate } from '../descent/motion'
import { effects } from '../winter/season'
import { createFireworks, type Options } from './fireworks'

const props = defineProps<{ options?: Options }>()
const root = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
let show: ReturnType<typeof createFireworks> | undefined
let sized: ResizeObserver | undefined
let watched: IntersectionObserver | undefined
let seen = true

function run() {
  if (!show) return
  if (!canAnimate || !effects.value) show.still()
  else if (seen && !document.hidden) show.play()
  else show.stop()
}
watch(effects, run)

onMounted(async () => {
  // Tests (jsdom) have no canvas or observers; the scene is decoration, so it is simply left out there.
  if (typeof ResizeObserver === 'undefined' || typeof IntersectionObserver === 'undefined' || !canvas.value) return
  // The digits are sampled from the headline font, so wait for it, but not for long.
  const font = `700 40px ${getComputedStyle(canvas.value).fontFamily}`
  await Promise.race([document.fonts?.load(font, '2027').catch(() => undefined), new Promise((r) => setTimeout(r, 1500))])
  if (!canvas.value || !root.value) return // left the page while the font loaded
  show = createFireworks(canvas.value, props.options)
  sized = new ResizeObserver(() => {
    show?.resize()
    if (!canAnimate || !effects.value) show?.still()
  })
  watched = new IntersectionObserver(([e]) => {
    seen = !!e?.isIntersecting
    run()
  })
  sized.observe(root.value)
  watched.observe(root.value)
  document.addEventListener('visibilitychange', run)
})
onBeforeUnmount(() => {
  show?.stop()
  sized?.disconnect()
  watched?.disconnect()
  document.removeEventListener('visibilitychange', run)
})

defineExpose({
  /** Send one up to a point on screen, or anywhere when no point is given. */
  launch(x?: number, y?: number) {
    const box = canvas.value?.getBoundingClientRect()
    if (!box || x === undefined || y === undefined) return show?.launch()
    show?.launch(x - box.left, y - box.top)
  },
  finale: () => canAnimate && effects.value && show?.finale(),
})
</script>

<template>
  <div ref="root" class="sky" aria-hidden="true">
    <img class="peaks" src="/newyear-peaks.svg" alt="" />
    <canvas ref="canvas" />
    <img class="city" src="/newyear-city.svg" alt="" />
  </div>
</template>

<style scoped>
.sky {
  position: absolute;
  inset: 0;
  overflow: hidden;
  background: linear-gradient(#120a24, #241043 48%, #55235c 78%, #8a3a5c);
}
.sky > * {
  position: absolute;
  inset: auto 0 0;
  width: 100%;
  max-width: none;
}
canvas {
  height: 100%;
  font-family: var(--font-headline);
}
.peaks {
  height: 54%;
  object-fit: cover;
  object-position: 62% 100%;
}
.city {
  height: 44%;
  object-fit: cover;
  object-position: 72% 100%;
}
</style>
