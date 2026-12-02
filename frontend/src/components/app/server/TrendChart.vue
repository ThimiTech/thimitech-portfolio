<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

/** A small time-series chart: one y-axis, at most two series (the first drawn as an area), a crosshair that snaps
 *  to the nearest sample, one tooltip listing every series, arrow keys to step, and a table view. */
export interface Series {
  label: string;
  /** a CSS colour, e.g. "var(--color-chart-in)" */
  color: string;
  values: (number | null)[];
}
const props = defineProps<{
  title: string;
  times: string[];
  series: Series[];
  format: (v: number) => string;
  /** top of the y-axis; default = the largest value */
  max?: number;
  height?: number;
}>();

const box = ref<HTMLElement | null>(null);
const width = ref(320);
const index = ref<number | null>(null);
const H = computed(() => props.height ?? 140);
const PAD = { top: 10, right: 8, bottom: 20, left: 8 };
let observer: ResizeObserver | undefined;

onMounted(() => {
  observer = new ResizeObserver(([e]) => (width.value = Math.max(200, e!.contentRect.width)));
  if (box.value) observer.observe(box.value);
});
onBeforeUnmount(() => observer?.disconnect());

const n = computed(() => props.times.length);
const top = computed(() => {
  const all = props.series.flatMap((s) => s.values.filter((v): v is number => v != null));
  return props.max ?? Math.max(1e-9, ...all) * 1.08;
});
const x = (i: number) => PAD.left + (n.value <= 1 ? 0 : (i / (n.value - 1)) * (width.value - PAD.left - PAD.right));
const y = (v: number) => PAD.top + (1 - Math.min(v, top.value) / top.value) * (H.value - PAD.top - PAD.bottom);
const base = computed(() => H.value - PAD.bottom);

/** Path segments break at gaps (null) instead of drawing through them. */
function line(values: (number | null)[]) {
  let d = "";
  let pen = false;
  values.forEach((v, i) => {
    if (v == null) return void (pen = false);
    d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    pen = true;
  });
  return d;
}
function area(values: (number | null)[]) {
  const pts = values.map((v, i) => (v == null ? null : [x(i), y(v)])).filter(Boolean) as number[][];
  if (pts.length < 2) return "";
  return `M${pts[0]![0]},${base.value}` + pts.map(([a, b]) => `L${a!.toFixed(1)},${b!.toFixed(1)}`).join("") + `L${pts[pts.length - 1]![0]},${base.value}Z`;
}
const grid = computed(() => [0.5, 1].map((f) => ({ y: y(top.value * f), label: props.format(top.value * f) })));
const timeFmt = computed(() => {
  const spanMs = n.value > 1 ? new Date(props.times[n.value - 1]!).getTime() - new Date(props.times[0]!).getTime() : 0;
  return spanMs > 36 * 3600e3
    ? (t: string) => new Date(t).toLocaleDateString(undefined, { weekday: "short", day: "numeric" })
    : (t: string) => new Date(t).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
});
const ticks = computed(() => (n.value < 2 ? [] : [0, Math.floor((n.value - 1) / 2), n.value - 1].map((i) => ({ x: x(i), label: timeFmt.value(props.times[i]!) }))));

function pick(e: PointerEvent) {
  const rect = (e.currentTarget as SVGElement).getBoundingClientRect();
  const px = ((e.clientX - rect.left) / rect.width) * width.value;
  const f = (px - PAD.left) / (width.value - PAD.left - PAD.right);
  index.value = Math.max(0, Math.min(n.value - 1, Math.round(f * (n.value - 1))));
}
function onKey(e: KeyboardEvent) {
  const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (step === undefined && e.key !== "Home" && e.key !== "End") return;
  e.preventDefault();
  if (e.key === "Home") index.value = 0;
  else if (e.key === "End") index.value = n.value - 1;
  else index.value = Math.max(0, Math.min(n.value - 1, (index.value ?? n.value - 1) + step!));
}
const tip = computed(() => {
  if (index.value == null || !n.value) return null;
  const i = index.value;
  const left = x(i);
  return {
    left, flip: left > width.value * 0.6, when: new Date(props.times[i]!).toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" }),
    rows: props.series.map((s) => ({ label: s.label, color: s.color, value: s.values[i] == null ? "—" : props.format(s.values[i]!) })),
    points: props.series.map((s) => (s.values[i] == null ? null : { cy: y(s.values[i]!), color: s.color })),
  };
});
const latest = computed(() => props.series.map((s) => [...s.values].reverse().find((v) => v != null) ?? null));
</script>

<template>
  <figure class="min-w-0 overflow-hidden">
    <figcaption class="mb-1 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <span class="text-sm font-medium text-ink">{{ title }}</span>
      <span v-if="series.length > 1" class="flex flex-wrap gap-3 text-xs text-ink/60">
        <span v-for="(s, i) in series" :key="s.label" class="flex items-center gap-1.5">
          <span class="inline-block h-2.5 w-3 rounded-[2px]" :style="{ background: s.color, opacity: i === 0 ? 0.35 : 1 }" aria-hidden="true" />
          {{ s.label }} <span class="readout text-ink">{{ latest[i] == null ? "—" : format(latest[i]!) }}</span>
        </span>
      </span>
      <span v-else-if="latest[0] != null" class="readout text-xs text-ink/60">now {{ format(latest[0]!) }}</span>
    </figcaption>
    <div ref="box" class="relative w-full min-w-0">
      <p v-if="n < 2" class="grid place-items-center rounded-lg border border-dashed border-ink/15 text-xs text-ink/50" :style="{ height: `${H}px` }">
        Collecting samples (one every 5 minutes)…
      </p>
      <svg
        v-else
        :viewBox="`0 0 ${width} ${H}`"
        :style="{ height: `${H}px` }"
        preserveAspectRatio="none"
        class="block w-full touch-none overflow-visible rounded outline-none focus-visible:ring-2 focus-visible:ring-flag/40"
        tabindex="0"
        role="img"
        :aria-label="`${title}. Use the arrow keys to read values.`"
        @pointermove="pick"
        @pointerdown="pick"
        @pointerleave="index = null"
        @keydown="onKey"
        @blur="index = null"
      >
        <g class="text-ink" aria-hidden="true">
          <line v-for="g in grid" :key="g.y" :x1="PAD.left" :x2="width - PAD.right" :y1="g.y" :y2="g.y" stroke="currentColor" stroke-opacity="0.08" />
          <line :x1="PAD.left" :x2="width - PAD.right" :y1="base" :y2="base" stroke="currentColor" stroke-opacity="0.2" />
          <text v-for="g in grid" :key="`l${g.y}`" :x="width - PAD.right" :y="g.y - 3" text-anchor="end" class="fill-current font-mono text-[10px]" fill-opacity="0.45">{{ g.label }}</text>
          <text v-for="(t, i) in ticks" :key="t.x" :x="t.x" :y="H - 5" :text-anchor="i === 0 ? 'start' : i === ticks.length - 1 ? 'end' : 'middle'" class="fill-current font-mono text-[10px]" fill-opacity="0.45">{{ t.label }}</text>
        </g>
        <path v-if="series[0]" :d="area(series[0].values)" :fill="series[0].color" fill-opacity="0.16" />
        <path v-for="s in series" :key="s.label" :d="line(s.values)" fill="none" :stroke="s.color" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
        <g v-if="tip">
          <line :x1="tip.left" :x2="tip.left" :y1="PAD.top" :y2="base" stroke="currentColor" class="text-ink" stroke-opacity="0.35" />
          <template v-for="(p, i) in tip.points" :key="i">
            <circle v-if="p" :cx="tip.left" :cy="p.cy" r="4" :fill="p.color" stroke="var(--color-sheet)" stroke-width="2" />
          </template>
        </g>
      </svg>
      <div
        v-if="tip"
        class="pointer-events-none absolute top-1 z-10 min-w-36 rounded-lg border border-ink/10 bg-sheet px-3 py-2 text-xs shadow-lg"
        :style="tip.flip ? { right: `${width - tip.left + 10}px` } : { left: `${tip.left + 10}px` }"
        role="status"
      >
        <p class="mb-1 text-ink/55">{{ tip.when }}</p>
        <p v-for="r in tip.rows" :key="r.label" class="flex items-center gap-2">
          <span class="inline-block h-0.5 w-3 rounded" :style="{ background: r.color }" aria-hidden="true" />
          <span class="readout font-semibold text-ink">{{ r.value }}</span>
          <span class="text-ink/55">{{ r.label }}</span>
        </p>
      </div>
    </div>
    <details v-if="n >= 2" class="mt-1 text-xs text-ink/55">
      <summary class="w-fit cursor-pointer hover:text-ink">Table</summary>
      <div class="relative mt-1 max-h-56 overflow-auto rounded-lg border border-ink/10">
        <table class="ledger-table">
          <thead><tr><th>Time</th><th v-for="s in series" :key="s.label">{{ s.label }}</th></tr></thead>
          <tbody>
            <tr v-for="(t, i) in [...times].reverse()" :key="t">
              <td class="readout">{{ new Date(t).toLocaleString() }}</td>
              <td v-for="s in series" :key="s.label" class="readout">{{ s.values[n - 1 - i] == null ? "—" : format(s.values[n - 1 - i]!) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>
  </figure>
</template>
