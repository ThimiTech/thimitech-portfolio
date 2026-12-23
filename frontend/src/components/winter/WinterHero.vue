<script setup lang="ts">
import { ref, computed, defineAsyncComponent } from 'vue'
const SnowFriends = defineAsyncComponent(() => import('./SnowFriends.vue'))
const field = ref<HTMLElement>()
const x = ref(0.18)
const distance = ref(0)
const size = computed(() => 54 + Math.min(distance.value / 8, 100))
const built = computed(() => distance.value >= 800)
let last = 0
function roll(dx: number) {
  const width = field.value!.clientWidth
  const edge = size.value / 2 / width
  const next = Math.max(edge, Math.min(1 - edge, x.value + dx / width))
  distance.value += Math.abs(next - x.value) * width
  x.value = next
}
function drag(e: PointerEvent) {
  if (!(e.currentTarget as HTMLElement).hasPointerCapture(e.pointerId)) return
  roll(e.clientX - last)
  last = e.clientX
}
function reset() {
  distance.value = 0
  x.value = 0.18
}
</script>
<template>
  <section id="home" ref="field" class="winter">
    <div class="message">
      <div class="greeting"><span>✦</span> Merry Christmas <span>✦</span></div>
      <h1>From place<br />to possibility.</h1>
      <p>
        We build web GIS platforms, software and AI that turn location data into tools people
        actually use.
      </p>
      <div class="actions">
        <RouterLink to="/#projects" class="btn btn-solid"
          >Explore our work <span>→</span></RouterLink
        >
        <RouterLink to="/#contact" class="btn">Start a project</RouterLink>
      </div>
    </div>
    <button
      class="ball"
      :class="{ built }"
      :style="{ left: x * 100 + '%', width: size + 'px' }"
      aria-label="Roll snowball with arrow keys or drag"
      @pointerdown="
        ;($event.currentTarget as HTMLElement).setPointerCapture($event.pointerId)
        last = $event.clientX
      "
      @pointermove="drag"
      @keydown.left.prevent="roll(-32)"
      @keydown.right.prevent="roll(32)"
      @click="!$event.detail && roll(x > 0.7 ? -70 : 70)"
    >
      <i :style="{ transform: 'rotate(' + distance + 'deg)' }" />
      <SnowFriends v-if="built" :angle="distance" />
    </button>
    <div class="hint" :class="{ moving: distance > 0, right: x < 0.5 }" aria-live="polite">
      <button v-if="distance" @click="reset">
        {{ built ? 'Snowman built!' : 'Snowball ' + Math.floor(distance / 8) + '%' }} · Reset ↺
      </button>
      <span v-else>↔ &nbsp; Drag the snowball to grow it</span>
    </div>
  </section>
</template>
<style scoped>
.descent .winter {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  height: max(720px, 100svh);
  background: #02282e;
  color: white;
  overflow: hidden;
}
.winter:before {
  content: '';
  position: absolute;
  inset: 54px 0 0;
  z-index: -1;
  background:
    linear-gradient(90deg, #00252edb, #00252e88 36%, transparent 61%) top/100% 100%,
    url(/winter.webp) center/100% 100%;
  mask-image: linear-gradient(transparent, black 9%);
}
.message {
  margin-left: max(7vw, (100vw - 1380px)/2);
  width: 45%;
  padding-bottom: 2vh;
}
.greeting {
  display: flex;
  align-items: center;
  gap: 13px;
  color: #ffd78c;
  text-transform: uppercase;
  letter-spacing: 0.2em;
  font-size: 14px;
  font-weight: 700;
}
.greeting span {
  font-size: 20px;
}
.winter h1 {
  font-size: clamp(65px, 7.25vw, 126px);
  line-height: 0.94;
  letter-spacing: -0.045em;
  margin: 24px 0 16px;
}
.message p {
  font-size: clamp(18px, 1.5vw, 24px);
  line-height: 1.5;
  max-width: 23em;
  color: #e4eff1;
}
.actions {
  display: flex;
  gap: 14px;
  margin-top: 32px;
}
.actions .btn {
  min-height: 54px;
  padding-inline: 26px;
  border-color: #ffffff80;
  color: white;
}
.actions .btn-solid {
  border-color: transparent;
  background: #de243e;
}
.actions span {
  font-size: 23px;
}
.ball,
.hint {
  position: absolute;
  bottom: 4%;
  z-index: 2;
  transform: translateX(-50%);
}
.ball {
  aspect-ratio: 1;
  border-radius: 50%;
  background: radial-gradient(circle at 38% 26%, white 8%, #e6f5ff 40%, #8caad0 80%, white);
  box-shadow:
    0 7px 9px -3px #173b6077,
    inset -3px -1px 5px #fff9;
  touch-action: none;
  cursor: grab;
}
.ball:active {
  cursor: grabbing;
}
.ball i {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  background:
    radial-gradient(#84a4c044 1px, transparent 2px) 0 0/9px 11px,
    radial-gradient(#fff9 1px, transparent 3px) 2px 7px/7px 8px;
}
.hint {
  left: calc(18% + 157px);
  bottom: calc(4% + 8px);
  padding: 9px 16px;
  background: #052d38de;
  color: white;
  font-size: 15px;
  border-radius: 30px;
  font-weight: 600;
  white-space: nowrap;
}
.hint button {
  cursor: pointer;
}
@media (max-aspect-ratio: 5/4) {
  .winter:before {
    background-size:
      100% 100%,
      auto 100%;
    background-position:
      center,
      75% center;
  }
}
@media (max-width: 800px), (max-aspect-ratio: 1/1) {
  .descent .winter {
    height: max(780px, 100svh);
    align-items: flex-start;
  }
  .winter:before {
    inset: 45% 0 0;
    background: url(/winter.webp) 87% bottom/auto 100%;
    mask-image: linear-gradient(transparent, black 17%);
  }
  .message {
    width: 92%;
    margin: 100px auto 0;
    text-align: center;
  }
  .winter h1 {
    font-size: clamp(49px, 12vw, 75px);
    margin: 15px 0 10px;
  }
  .message p {
    font-size: 17px;
    margin: auto;
  }
  .actions,
  .greeting {
    justify-content: center;
    gap: 8px;
  }
  .actions {
    margin-top: 20px;
  }
  .actions .btn {
    font-size: 14px;
    padding-inline: 12px;
    min-height: 46px;
  }
  .hint {
    left: 59%;
    font-size: 13px;
    bottom: 18px;
  }
  .ball {
    bottom: 10px;
  }
}
.built {
  background: transparent;
  box-shadow: none;
}
.built i {
  display: none;
}
.hint.moving {
  left: 6%;
  transform: none;
}
.hint.moving.right {
  left: auto;
  right: 6%;
}
.hint.moving {
  pointer-events: none;
}
.hint.moving button {
  pointer-events: auto;
}
@media (max-width: 480px) {
  .hint.moving {
    bottom: 170px;
    font-size: 12px;
  }
  .winter:before {
    inset: 47% 0 0;
  }
}
</style>
