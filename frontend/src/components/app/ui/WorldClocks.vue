<script setup lang="ts">
// Top-bar clocks for the places the team works with: Nepal, Dubai and Bhutan. Ticks on the minute.
import { onBeforeUnmount, onMounted, ref } from "vue";

const ZONES = [
  { id: "np", label: "Nepal", short: "NPT", tz: "Asia/Kathmandu" },
  { id: "ae", label: "Dubai", short: "GST", tz: "Asia/Dubai" },
  { id: "bt", label: "Bhutan", short: "BTT", tz: "Asia/Thimphu" },
] as const;

const now = ref(new Date());
let timer: ReturnType<typeof setTimeout> | undefined;
function tick() {
  now.value = new Date();
  timer = setTimeout(tick, 60_000 - (Date.now() % 60_000) + 50);
}
onMounted(tick);
onBeforeUnmount(() => clearTimeout(timer));

const time = (tz: string) => new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(now.value);
const day = (tz: string) => new Intl.DateTimeFormat("en-GB", { timeZone: tz, weekday: "short" }).format(now.value);
const full = (tz: string) =>
  new Intl.DateTimeFormat("en-GB", { timeZone: tz, weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZoneName: "shortOffset" }).format(now.value);
</script>

<template>
  <ul class="flex items-center gap-1" aria-label="World clocks">
    <li v-for="z in ZONES" :key="z.id"
      class="flex items-baseline gap-1.5 rounded-lg border border-ink/10 bg-sheet/50 px-2 py-1"
      :title="`${z.label}: ${full(z.tz)}`">
      <span class="font-mono text-[9.5px] tracking-[0.12em] text-ink/45 uppercase">{{ z.label }}</span>
      <time class="readout text-[13px] text-ink tabular-nums" :aria-label="`${z.label} time ${time(z.tz)}, ${day(z.tz)}`">{{ time(z.tz) }}</time>
    </li>
  </ul>
</template>
