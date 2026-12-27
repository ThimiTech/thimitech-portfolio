<script setup lang="ts">
/** The New Year opening: the year in fireworks over the valley, counting down on Nepal's clock.
 *  It sits above the page and nothing below depends on it. */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { canAnimate } from '../descent/motion'
import { effects, toggleEffects } from '../winter/season'
import FireworkSky from './FireworkSky.vue'
import { countdown, newYearAt } from './when'

const sky = ref<InstanceType<typeof FireworkSky>>()
const now = ref(Date.now())
const party = computed(() => newYearAt(now.value))
const left = computed(() => countdown(party.value.midnight - now.value))
const year = party.value.year
// Midnight in Nepal on the visitor's own clock, unless they share it.
const local = computed(() => {
  const at = new Date(party.value.midnight)
  if (at.getTimezoneOffset() === -345) return ''
  return at.toLocaleString('en-GB', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
})

const narrow = (w: number) => w <= 900
const options = {
  text: String(year),
  place: (w: number, h: number) => (narrow(w) ? { x: 0.5, y: Math.min(0.25, 175 / h), w: Math.min(0.78, 420 / w) } : { x: 0.735, y: 0.33, w: 0.43 }),
  span: (w: number): [number, number] => (narrow(w) ? [0.08, 0.92] : [0.48, 0.97]),
}

watch(() => party.value.here, (here) => here && sky.value?.finale())
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => (timer = setInterval(() => (now.value = Date.now()), 1000)))
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section id="home" class="newyear-hero night" aria-labelledby="newyear-title" @click.self="sky?.launch($event.clientX, $event.clientY)">
    <FireworkSky ref="sky" class="behind" :options="options" />
    <div class="message">
      <h1 id="newyear-title">Happy <span>New Year</span> from Thimi.</h1>
      <p v-if="party.here">It’s {{ year }} in Nepal. Thank you for mapping with us last year. Tell us what you want to build in this one.</p>
      <p v-else>Thank you for mapping with us this year. Tell us what you want to build in {{ year }}.</p>
      <div v-if="!party.here" class="count" role="timer" aria-live="off">
        <span v-for="u in left" :key="u.label"><b>{{ String(u.value).padStart(2, '0') }}</b> {{ u.label }}</span>
        <small>until midnight in Nepal<template v-if="local"> ({{ local }} your time)</template></small>
      </div>
      <div class="actions">
        <RouterLink to="/#contact" class="btn btn-solid">Start a project</RouterLink>
        <RouterLink to="/#projects" class="btn">Explore our work</RouterLink>
      </div>
    </div>
    <div v-if="canAnimate" class="controls">
      <button v-if="effects" type="button" @click="sky?.launch()">Light a firework</button>
      <button type="button" @click="toggleEffects">{{ effects ? 'Pause' : 'Play fireworks' }}</button>
    </div>
  </section>
</template>

<style scoped>
.descent .newyear-hero {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  height: max(700px, 100svh);
  overflow: hidden;
  background: #120a24;
  color: #fff;
}
.behind {
  z-index: -1;
  pointer-events: none;
}
/* Keeps the message readable where the snow peaks pass behind it. */
.newyear-hero::after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  background: linear-gradient(90deg, #150b28d9, #150b2899 32%, transparent 52%);
  pointer-events: none;
}
.message {
  width: min(43vw, 640px);
  margin-left: max(7vw, (100vw - 1380px) / 2);
  padding-block: 76px 9vh;
  pointer-events: none;
}
.message .actions {
  pointer-events: auto;
}
.descent h1 {
  margin: 0;
  font-size: clamp(52px, min(6.6vw, 10.6svh), 116px);
  line-height: 0.93;
  letter-spacing: -0.04em;
}
h1 span {
  white-space: nowrap;
}
.message > p {
  max-width: 27em;
  margin: 22px 0 0;
  font-size: clamp(17px, 1.4vw, 21px);
  line-height: 1.5;
  text-wrap: pretty;
  color: #eadff5;
}
.count {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 26px;
  margin-top: 26px;
  font-size: 15px;
  color: #dccbec;
}
.count b {
  display: block;
  font: 700 clamp(34px, 3.2vw, 50px) / 1 var(--font-headline);
  font-variant-numeric: tabular-nums;
  color: #ffd978;
}
.count small {
  flex: 1 0 100%;
  text-wrap: balance;
  margin-top: 4px;
  font-size: 15px;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 28px;
}
.actions .btn {
  min-height: 52px;
  padding-inline: 26px;
}
.actions .btn:not(.btn-solid) {
  background: #1a0e30b0;
}
.controls {
  position: absolute;
  right: 28px;
  bottom: 22px;
  display: flex;
  gap: 8px;
}
.controls button {
  min-height: 44px;
  padding: 0 16px;
  border: 1px solid #ffffff4d;
  border-radius: 99px;
  background: #150a26e0;
  font: 600 15px var(--font-body);
  color: #fff;
  cursor: pointer;
}
.controls button:hover {
  background: #3a2259;
}

/* Phones and tablets: the year on top, the message under it, the town at the foot. */
@media (max-width: 900px) {
  .descent .newyear-hero {
    height: auto;
    min-height: max(820px, 100svh);
    align-items: flex-start;
  }
  .message {
    width: min(88vw, 560px);
    margin: 278px auto 0;
    padding-block: 0 210px;
    text-align: center;
  }
  .newyear-hero::after {
    background: linear-gradient(transparent 28%, #150b2888 40%, #150b2888 66%, transparent 82%);
  }
  .descent h1 {
    font-size: clamp(42px, 11.5vw, 72px);
  }
  .message > p {
    margin: 14px auto 0;
  }
  .count,
  .actions {
    justify-content: center;
  }
  .count {
    margin-top: 18px;
    gap: 4px 20px;
  }
  .actions {
    margin-top: 20px;
  }
  .actions .btn {
    padding-inline: 18px;
  }
  .behind :deep(.peaks) {
    height: max(330px, 42%);
  }
  .behind :deep(.city) {
    height: max(200px, 26%);
  }
  .controls {
    right: 0;
    bottom: 16px;
    left: 0;
    justify-content: center;
  }
}
</style>
