<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { errorText } from "@/components/app/ai/ai";
import TrendChart from "./TrendChart.vue";
import { ago, count, serverApi, TONE_CLASS, type ErrorGroup, type ErrorReport } from "./server";

/** Errors and exceptions from every hosted service's journal, grouped so one failure repeated a thousand times is
 *  one row; plus what nginx itself logged (upstream refused, timeouts). Refreshes every minute while visible. */
const RANGES = [
  { h: 1, label: "1 h" },
  { h: 6, label: "6 h" },
  { h: 24, label: "24 h" },
  { h: 72, label: "3 d" },
  { h: 168, label: "7 d" },
];
const hours = ref(24);
const unit = ref("");
const data = ref<ErrorReport | null>(null);
const loading = ref(false);
const error = ref("");
let timer: number | undefined;

async function load() {
  window.clearTimeout(timer);
  if (document.visibilityState === "visible") {
    loading.value = true;
    try {
      data.value = await serverApi.errors(hours.value, unit.value || undefined);
      error.value = "";
    } catch (e) {
      error.value = errorText(e, "Couldn't read the service logs.");
    } finally {
      loading.value = false;
    }
  }
  timer = window.setTimeout(load, 60000);
}
function onVisible() {
  if (document.visibilityState === "visible") load();
}
watch([hours, unit], load);
onMounted(() => {
  load();
  document.addEventListener("visibilitychange", onVisible);
});
onBeforeUnmount(() => {
  window.clearTimeout(timer);
  document.removeEventListener("visibilitychange", onVisible);
});

const times = computed(() => data.value?.series.map((s) => s.at) ?? []);
const query = ref("");
const groups = computed(() => {
  const q = query.value.trim().toLowerCase();
  const all = data.value?.groups ?? [];
  return q ? all.filter((g) => `${g.unit} ${g.project} ${g.key} ${g.sample}`.toLowerCase().includes(q)) : all;
});
function level(g: ErrorGroup) {
  if (g.priority != null && g.priority <= 2) return { label: "Critical", cls: TONE_CLASS.bad };
  if (g.priority != null && g.priority <= 3) return { label: "Error", cls: TONE_CLASS.bad };
  return { label: /exception|traceback|error:/i.test(g.sample) ? "Exception" : "Error line", cls: TONE_CLASS.warn };
}
function recent(g: ErrorGroup) {
  return g.last ? Date.now() - new Date(g.last).getTime() < 15 * 60000 : false;
}
function bars(values: number[]) {
  const max = Math.max(1, ...values);
  return values.map((v, i) => ({ x: i * 3, h: v ? Math.max(2, (v / max) * 16) : 0 }));
}
</script>

<template>
  <div class="grid grid-cols-1 gap-6">
    <div class="flex flex-wrap items-center gap-3">
      <div class="flex gap-1" role="group" aria-label="Time range">
        <button v-for="r in RANGES" :key="r.h" type="button" class="rounded-full px-2.5 py-1 text-xs" :aria-pressed="hours === r.h"
          :class="hours === r.h ? 'bg-flag/12 font-semibold text-flag' : 'text-ink/70 hover:bg-panel'" @click="hours = r.h">{{ r.label }}</button>
      </div>
      <label class="flex items-center gap-2 text-xs text-ink/70">
        <span class="sr-only sm:not-sr-only">Service</span>
        <select v-model="unit" class="input w-auto max-w-[16rem] py-1 text-xs">
          <option value="">All services</option>
          <option v-for="u in data?.all_units ?? []" :key="u" :value="u">{{ u }}</option>
        </select>
      </label>
      <input v-model="query" type="search" class="input w-auto min-w-0 flex-1 py-1 text-xs sm:max-w-xs" placeholder="Filter messages…" aria-label="Filter messages" />
      <button type="button" class="btn-ink btn-sm ml-auto" :disabled="loading" @click="load">{{ loading ? "Reading…" : "Refresh" }}</button>
    </div>

    <p v-if="error" class="rounded-xl border border-rust/30 bg-rust/5 px-4 py-3 text-sm text-rust" role="alert">{{ error }}</p>
    <p v-if="!data && !error" class="py-16 text-center text-sm text-ink/65" role="status">Reading the service logs…</p>

    <template v-if="data">
      <p v-if="!data.available" class="rounded-xl border border-contour/40 bg-contour/10 px-4 py-3 text-sm text-contour-ink" role="status">
        The systemd journal isn't readable on this machine, so service errors can't be shown. nginx's errors are below.
      </p>

      <template v-else>
        <section class="panel" aria-labelledby="er-overview">
          <div class="panel-head flex-wrap">
            <h2 id="er-overview" class="font-medium">
              <span class="readout">{{ count(data.total) }}</span> error lines in {{ data.groups.length }} kinds
            </h2>
            <span class="text-xs text-ink/65">from {{ count(data.scanned) }} journal lines<template v-if="data.truncated"> (the newest only: narrow the range or pick a service for more)</template></span>
          </div>
          <div class="panel-body grid grid-cols-1 gap-4">
            <div v-if="data.units.length" class="flex flex-wrap gap-2" role="group" aria-label="Errors per service">
              <button v-for="u in data.units" :key="u.unit" type="button" class="rounded-full border px-2.5 py-0.5 text-xs"
                :class="unit === u.unit ? 'border-flag bg-flag/10 font-semibold text-flag' : 'border-ink/15 text-ink/70 hover:bg-panel'" :aria-pressed="unit === u.unit"
                @click="unit = unit === u.unit ? '' : u.unit">
                <span class="font-mono">{{ u.unit }}</span><span v-if="u.project" class="opacity-60"> · {{ u.project }}</span>
                <span class="readout ml-1 font-semibold">{{ count(u.count) }}</span>
              </button>
            </div>
            <TrendChart title="Error lines per hour" :times="times" :format="(v) => count(v)" :height="110"
              :series="[{ label: 'Errors', color: 'var(--color-chart-out)', values: data.series.map((s) => s.count) }]" />
          </div>
        </section>

        <section class="panel" aria-labelledby="er-groups">
          <h2 id="er-groups" class="panel-head font-medium">Grouped errors <span class="text-xs font-normal text-ink/65">· newest first · open one for the full message and the lines before it</span></h2>
          <ul class="divide-y divide-ink/10">
            <li v-for="g in groups" :key="`${g.unit}|${g.key}`">
              <details class="group">
                <summary class="grid grid-cols-1 cursor-pointer gap-1 px-4 py-2.5 hover:bg-panel/50 sm:grid-cols-[auto_minmax(0,1fr)_auto] sm:items-center sm:gap-3 sm:px-5">
                  <span class="flex items-center gap-2">
                    <span class="readout min-w-10 rounded-full bg-ink/[0.06] px-2 text-center text-xs font-semibold text-ink">×{{ count(g.count) }}</span>
                    <span class="rounded-full border px-2 text-xs leading-5" :class="level(g).cls">{{ level(g).label }}</span>
                  </span>
                  <span class="min-w-0">
                    <span class="block truncate font-mono text-xs text-ink" :title="g.key">{{ g.key }}</span>
                    <span class="block text-xs text-ink/65">
                      <span class="font-mono">{{ g.unit }}</span><template v-if="g.project"> · {{ g.project }}</template>
                      · last {{ ago(g.last) }}<span v-if="recent(g)" class="font-medium text-rust"> · happening now</span>
                      <template v-if="g.count > 1"> · first {{ ago(g.first) }}</template>
                    </span>
                  </span>
                  <svg v-if="g.spark.some((v) => v)" :width="g.spark.length * 3" height="16" class="hidden sm:block" role="img"
                    :aria-label="`Per hour, peak ${Math.max(...g.spark)}`">
                    <rect v-for="(b, i) in bars(g.spark)" :key="i" :x="b.x" :y="16 - b.h" width="2" :height="b.h" rx="1" fill="var(--color-chart-out)" />
                  </svg>
                </summary>
                <div class="grid gap-2 px-4 pb-4 sm:px-5">
                  <div v-if="g.context.length">
                    <p class="mb-1 text-xs text-ink/65">Lines before it (latest occurrence)</p>
                    <pre class="max-h-64 overflow-auto rounded-lg border border-ink/10 bg-panel/50 p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap text-ink/70">{{ g.context.join("\n") }}</pre>
                  </div>
                  <div>
                    <p class="mb-1 text-xs text-ink/65">Latest message</p>
                    <pre class="max-h-64 overflow-auto rounded-lg border border-rust/20 bg-rust/5 p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap text-ink">{{ g.sample }}</pre>
                  </div>
                </div>
              </details>
            </li>
            <li v-if="!groups.length" class="px-5 py-10 text-center text-sm text-ink/65">
              {{ query ? "No error matches that filter." : "No errors or exceptions in this range." }}
            </li>
          </ul>
        </section>
      </template>

      <section class="panel" aria-labelledby="er-nginx">
        <div class="panel-head flex-wrap">
          <h2 id="er-nginx" class="font-medium">nginx errors</h2>
          <span class="text-xs text-ink/65">{{ count(data.nginx.total) }} in this range · the web server couldn't reach an app, timed out, or refused a request</span>
        </div>
        <ul v-if="data.nginx.groups.length" class="divide-y divide-ink/10">
          <li v-for="n in data.nginx.groups" :key="`${n.host}|${n.message}`" class="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-5 py-2 text-xs">
            <span class="readout w-12 shrink-0 font-semibold text-ink">×{{ count(n.count) }}</span>
            <span class="font-mono text-ink/70">{{ n.host || "shared log" }}</span>
            <span class="min-w-0 flex-1 break-words font-mono text-ink">{{ n.message }}</span>
          </li>
        </ul>
        <p v-else class="px-5 py-6 text-center text-xs text-ink/65">None.</p>
      </section>
      <p class="text-xs text-ink/65">Read live from the journal of each service listed under Services (whatever an app prints to its error output lands
        there). Lines are grouped by service and message with numbers, ids and quoted values collapsed; passwords, tokens and long keys are masked.</p>
    </template>
  </div>
</template>
