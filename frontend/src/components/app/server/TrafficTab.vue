<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "@/components/app/ui/toast";
import { errorText } from "@/components/app/ai/ai";
import TrendChart from "./TrendChart.vue";
import TopList from "./TopList.vue";
import {
  ago, bytes, change, count, LOG_FORMAT, serverApi, TONE_CLASS, TONE_DOT, trafficTone,
  type TrafficDomain, type TrafficReport,
} from "./server";

/** Traffic for every hosted domain, from nginx's logs: hits, API calls, visitors, errors, speed, bots and probes.
 *  Short ranges refresh every 30 s while the tab is visible (the server reads new log lines first). */
const RANGES = [
  { h: 1, label: "1 h" },
  { h: 6, label: "6 h" },
  { h: 24, label: "24 h" },
  { h: 168, label: "7 d" },
  { h: 720, label: "30 d" },
];
const SHARED = "__shared__"; // the select's value for host '' (no real domain has underscores)

const hours = ref(24);
const host = ref<string | null>(null);
const data = ref<TrafficReport | null>(null);
const loading = ref(false);
const error = ref("");
const live = ref(true);
let timer: number | undefined;

async function load() {
  window.clearTimeout(timer);
  if (document.visibilityState === "visible") {
    loading.value = true;
    try {
      data.value = await serverApi.traffic(hours.value, host.value);
      error.value = "";
    } catch (e) {
      error.value = errorText(e, "Couldn't read the traffic.");
    } finally {
      loading.value = false;
    }
  }
  if (live.value) timer = window.setTimeout(load, hours.value <= 24 ? 30000 : 300000);
}
function onVisible() {
  if (document.visibilityState === "visible" && live.value) load();
}
watch([hours, host], load);
watch(live, (on) => (on ? load() : window.clearTimeout(timer)));
onMounted(() => {
  load();
  document.addEventListener("visibilitychange", onVisible);
});
onBeforeUnmount(() => {
  window.clearTimeout(timer);
  document.removeEventListener("visibilitychange", onVisible);
});

const select = computed({
  get: () => (host.value === null ? "" : host.value === "" ? SHARED : host.value),
  set: (v: string) => (host.value = v === "" ? null : v === SHARED ? "" : v),
});
function hostLabel(h: string) {
  return h === "" ? "Shared log (domain not recorded)" : h === "(other)" ? "Other names (unknown Host header)" : h;
}

const t = computed(() => data.value?.totals);
const p = computed(() => data.value?.previous);
const times = computed(() => data.value?.series.map((s) => s.at) ?? []);
const stepLabel = computed(() => {
  const s = data.value?.step ?? 5;
  return s >= 60 ? "per hour" : s === 1 ? "per minute" : `per ${s} minutes`;
});
const rangeLabel = computed(() => RANGES.find((r) => r.h === hours.value)?.label ?? `${hours.value} h`);
const fmt = (v: number) => count(v);

interface Tile { label: string; value: string; detail: string; delta?: number | null; bad?: boolean; good?: "up" | "down" }
const tiles = computed<Tile[]>(() => {
  const a = t.value;
  const b = p.value;
  if (!a || !b) return [];
  const pct = (n: number) => (a.requests ? `${((n / a.requests) * 100).toFixed(n / a.requests < 0.1 ? 1 : 0)}% of requests` : "—");
  return [
    { label: "Requests", value: count(a.requests), detail: `${count(a.s2xx)} OK · ${count(a.s3xx)} redirects`, delta: change(a.requests, b.requests), good: "up" },
    { label: "API calls", value: count(a.api), detail: pct(a.api), delta: change(a.api, b.api), good: "up" },
    { label: "Visitors", value: a.visitors == null ? "—" : count(a.visitors), detail: a.visitors == null ? "counted for ranges up to 48 h" : "distinct addresses" },
    { label: "Server errors (5xx)", value: count(a.s5xx), detail: a.error_rate == null ? "no requests" : `${a.error_rate}% of requests`, delta: change(a.s5xx, b.s5xx), bad: (a.error_rate ?? 0) >= 1, good: "down" },
    { label: "Client errors (4xx)", value: count(a.s4xx), detail: a.client_error_rate == null ? "no requests" : `${a.client_error_rate}% · not found, denied…`, delta: change(a.s4xx, b.s4xx), good: "down" },
    { label: "Bandwidth", value: bytes(a.bytes_out), detail: "response bodies sent", delta: change(a.bytes_out, b.bytes_out) },
    { label: "Avg response", value: a.avg_ms == null ? "—" : `${count(a.avg_ms)} ms`, detail: a.avg_ms == null ? "nginx doesn't log timing yet" : `${count(a.slow)} took over 1 s`, bad: (a.avg_ms ?? 0) > 1000 },
    { label: "Bots · probes", value: `${count(a.bots)} · ${count(a.probes)}`, detail: `${pct(a.bots)} automated · probes = attack scans` },
  ];
});
function deltaText(tile: Tile) {
  if (tile.delta == null) return "";
  return `${tile.delta > 0 ? "+" : tile.delta < 0 ? "−" : "±"}${Math.abs(tile.delta)}%`;
}
function deltaClass(tile: Tile) {
  if (tile.delta == null || tile.delta === 0 || !tile.good) return "text-ink/65";
  const better = tile.good === "up" ? tile.delta > 0 : tile.delta < 0;
  return better ? "text-moss" : "text-rust";
}

const domains = computed(() => data.value?.domains ?? []);
const activeDomains = computed(() => domains.value.filter((d) => d.requests || d.configured));
const totalRequests = computed(() => domains.value.reduce((s, d) => s + d.requests, 0));
function domainState(d: TrafficDomain) {
  const tone = trafficTone(d);
  const label = d.up === false ? "Down" : tone === "bad" ? "Failing" : tone === "warn" ? "Errors" : d.requests ? "Serving" : d.up ? "Quiet" : "No data";
  return { tone, label };
}
function sparkPath(values: number[]) {
  const max = Math.max(1, ...values);
  return values.map((v, i) => ({ x: i * 4, h: Math.max(v ? 2 : 0.5, (v / max) * 18) }));
}

const exposed = computed(() => data.value?.top.exposed ?? []);
const edgeShare = computed(() => (t.value?.requests ? (data.value!.cloudflare_edge / t.value.requests) * 100 : 0));
const hostNote = computed(() => (host.value === null ? "all domains" : hostLabel(host.value)));

async function copyFormat() {
  try {
    await navigator.clipboard.writeText(LOG_FORMAT);
    toast.success("Copied the nginx log format.");
  } catch {
    toast.error("Couldn't copy: select the text instead.");
  }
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
        <span class="sr-only sm:not-sr-only">Domain</span>
        <select v-model="select" class="input w-auto max-w-[16rem] py-1 text-xs">
          <option value="">All domains</option>
          <option v-for="d in domains" :key="d.host" :value="d.host === '' ? SHARED : d.host">{{ hostLabel(d.host) }}{{ d.requests ? ` · ${count(d.requests)}` : "" }}</option>
        </select>
      </label>
      <span class="ml-auto flex items-center gap-2 text-xs text-ink/65">
        <span class="relative flex h-2 w-2" aria-hidden="true">
          <span v-if="live && hours <= 24" class="absolute inset-0 animate-ping rounded-full bg-moss/50" />
          <span class="relative h-2 w-2 rounded-full" :class="live ? 'bg-moss' : 'bg-ink/30'" />
        </span>
        <span aria-live="off">{{ live ? (hours <= 24 ? "Live · every 30 s" : "Every 5 min") : "Paused" }}<template v-if="data?.ingested_at"> · logs read {{ ago(data.ingested_at) }}</template></span>
        <button type="button" class="btn-ghost btn-sm" :aria-pressed="!live" @click="live = !live">{{ live ? "Pause" : "Resume" }}</button>
        <button type="button" class="btn-ink btn-sm" :disabled="loading" @click="load">{{ loading ? "Reading…" : "Refresh" }}</button>
      </span>
    </div>

    <p v-if="error" class="rounded-xl border border-rust/30 bg-rust/5 px-4 py-3 text-sm text-rust" role="alert">{{ error }}</p>
    <p v-if="!data && !error" class="py-16 text-center text-sm text-ink/65" role="status">Reading nginx's logs…</p>

    <template v-if="data && t">
      <p v-if="!data.sources.length" class="rounded-xl border border-contour/40 bg-contour/10 px-4 py-3 text-sm text-contour-ink" role="status">
        No nginx access logs were found on this machine. Traffic appears here once the workspace runs on the server that hosts the sites.
      </p>

      <!-- things to act on -->
      <ul v-if="exposed.length" class="grid gap-2" aria-label="Security warnings">
        <li class="rounded-xl border px-4 py-3 text-sm" :class="TONE_CLASS.bad">
          <p class="font-medium">Scanner paths that got a 200 answer</p>
          <p class="mt-0.5 text-xs opacity-90">Bots asked for files that should never be public, and the site answered "OK". If that's a page your app
            returns for any path, it's harmless; if it served the real file (<span class="font-mono">.env</span>, <span class="font-mono">.git</span>), block it in nginx and rotate what it exposed.</p>
          <p class="mt-1 flex flex-wrap gap-x-3 font-mono text-xs">
            <span v-for="e in exposed" :key="e.key">{{ e.key }} × {{ e.count }}</span>
          </p>
        </li>
      </ul>

      <div class="grid grid-cols-2 gap-3 lg:grid-cols-4" :aria-label="`Totals for ${hostNote}, last ${rangeLabel}`" role="group">
        <div v-for="tile in tiles" :key="tile.label" class="panel px-4 py-3">
          <p class="text-xs text-ink/65">{{ tile.label }}</p>
          <p class="mt-0.5 flex items-baseline gap-2">
            <span class="readout text-xl font-semibold" :class="tile.bad ? 'text-rust' : 'text-ink'">{{ tile.value }}</span>
            <span v-if="deltaText(tile)" class="readout text-xs" :class="deltaClass(tile)" :title="`Compared with the ${rangeLabel} before`">{{ deltaText(tile) }}</span>
          </p>
          <p class="mt-0.5 truncate text-xs text-ink/65" :title="tile.detail">{{ tile.detail }}</p>
        </div>
      </div>

      <section class="panel" aria-labelledby="tr-charts">
        <div class="panel-head flex-wrap">
          <h2 id="tr-charts" class="font-medium">Over time <span class="text-xs font-normal text-ink/65">· {{ hostNote }} · {{ stepLabel }}</span></h2>
        </div>
        <div class="panel-body grid grid-cols-1 gap-8 lg:grid-cols-2">
          <TrendChart title="Requests, and how many were API calls" :times="times" :format="fmt"
            :series="[{ label: 'Requests', color: 'var(--color-chart-in)', values: data.series.map((s) => s.requests) },
                      { label: 'API', color: 'var(--color-chart-out)', values: data.series.map((s) => s.api) }]" />
          <TrendChart title="Errors: server (5xx) and client (4xx)" :times="times" :format="fmt"
            :series="[{ label: '4xx', color: 'var(--color-chart-in)', values: data.series.map((s) => s.s4xx) },
                      { label: '5xx', color: 'var(--color-chart-out)', values: data.series.map((s) => s.s5xx) }]" />
        </div>
      </section>

      <section v-if="host === null" class="panel" aria-labelledby="tr-domains">
        <div class="panel-head flex-wrap">
          <h2 id="tr-domains" class="font-medium">Domains</h2>
          <span class="text-xs text-ink/65">Every site in nginx, busiest first · choose one to see only its traffic</span>
        </div>
        <div class="relative overflow-x-auto">
          <table class="ledger-table min-w-[820px]">
            <thead>
              <tr>
                <th>Domain</th><th class="text-right">Requests</th><th class="text-right">Change</th><th class="text-right">API</th>
                <th class="text-right">Visitors</th><th class="text-right">4xx</th><th class="text-right">5xx</th><th class="text-right">Avg</th>
                <th><span class="sr-only">Requests per hour</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="d in activeDomains" :key="d.host" class="cursor-pointer hover:bg-panel/50" @click="host = d.host">
                <td class="max-w-[18rem]">
                  <span class="flex items-center gap-2">
                    <span class="h-2 w-2 shrink-0 rounded-full" :class="TONE_DOT[domainState(d).tone]" aria-hidden="true" />
                    <button type="button" class="truncate text-left font-mono text-sm font-medium text-ink hover:underline" @click.stop="host = d.host">{{ hostLabel(d.host) }}</button>
                    <span class="shrink-0 rounded-full border px-1.5 text-xs leading-4" :class="TONE_CLASS[domainState(d).tone]">{{ domainState(d).label }}</span>
                  </span>
                  <span v-if="d.up !== null || totalRequests" class="mt-0.5 block text-xs text-ink/65">
                    <template v-if="d.status">health check HTTP {{ d.status }} · {{ d.ms }} ms</template>
                    <template v-else-if="d.up === false">not answering</template>
                    <template v-if="totalRequests && d.requests"> · {{ ((d.requests / totalRequests) * 100).toFixed(1) }}% of traffic</template>
                  </span>
                </td>
                <td class="readout text-right">{{ count(d.requests) }}</td>
                <td class="readout text-right text-xs" :class="change(d.requests, d.previous) == null ? 'text-ink/65' : 'text-ink/70'">
                  {{ change(d.requests, d.previous) == null ? "—" : `${change(d.requests, d.previous)! > 0 ? "+" : ""}${change(d.requests, d.previous)}%` }}
                </td>
                <td class="readout text-right">{{ count(d.api) }}</td>
                <td class="readout text-right">{{ count(d.visitors) }}</td>
                <td class="readout text-right">{{ count(d.s4xx) }}</td>
                <td class="readout text-right" :class="(d.error_rate ?? 0) >= 1 && d.requests >= 20 ? 'font-semibold text-rust' : ''">
                  {{ count(d.s5xx) }}<span v-if="d.error_rate" class="text-xs font-normal text-ink/65"> · {{ d.error_rate }}%</span>
                </td>
                <td class="readout text-right">{{ d.avg_ms == null ? "—" : `${count(d.avg_ms)} ms` }}</td>
                <td>
                  <svg v-if="d.spark.some((v) => v)" :width="d.spark.length * 4" height="18" class="block" role="img"
                    :aria-label="`Requests per hour, peak ${count(Math.max(...d.spark))}`">
                    <rect v-for="(b, i) in sparkPath(d.spark)" :key="i" :x="b.x" :y="18 - b.h" width="3" :height="b.h" rx="1"
                      :fill="d.spark_errors[i] ? 'var(--color-chart-out)' : 'var(--color-chart-in)'" :fill-opacity="d.spark_errors[i] ? 0.9 : 0.55">
                      <title>{{ count(d.spark[i]) }} requests{{ d.spark_errors[i] ? `, ${d.spark_errors[i]} server errors` : "" }}</title>
                    </rect>
                  </svg>
                </td>
              </tr>
              <tr v-if="!activeDomains.length"><td colspan="9" class="py-8 text-center text-sm text-ink/65">No domains found in nginx's enabled sites.</td></tr>
            </tbody>
          </table>
        </div>
      </section>
      <p v-else class="-mt-3 text-sm">
        <button type="button" class="text-river hover:underline" @click="host = null">Back to all domains</button>
      </p>

      <div class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        <TopList title="Pages" :rows="data.top.paths" :total="t.requests" empty="No page views in this range." />
        <TopList title="API endpoints" :rows="data.top.api" :total="t.api" empty="No API calls in this range." />
        <TopList title="Errors by path" :rows="data.top.errors" tone="out" empty="No 4xx or 5xx answers in this range." />
        <section class="panel min-w-0" aria-label="Slowest endpoints">
          <h3 class="panel-head text-sm font-medium">Slowest endpoints</h3>
          <ol v-if="data.top.slow.length" class="divide-y divide-ink/10">
            <li v-for="s in data.top.slow.slice(0, 10)" :key="s.key" class="flex items-baseline gap-3 px-4 py-1.5 text-xs" :title="`${s.count} requests, slowest ${s.max_ms} ms`">
              <span class="min-w-0 flex-1 truncate font-mono text-ink/80">{{ s.key }}</span>
              <span class="readout shrink-0" :class="s.avg_ms > 1000 ? 'text-rust' : 'text-ink'">{{ count(s.avg_ms) }} ms</span>
              <span class="readout w-14 shrink-0 text-right text-ink/65">max {{ count(s.max_ms) }}</span>
            </li>
          </ol>
          <p v-else class="px-4 py-6 text-center text-xs text-ink/65">
            {{ data.has_timing ? "Not enough timed requests yet." : "nginx doesn't log response times yet (see Log sources below)." }}
          </p>
        </section>
        <TopList title="Status codes" :rows="data.top.codes" :total="t.requests" />
        <TopList title="Clients" :rows="data.top.agents" :total="t.requests" :mono="false" />
        <TopList v-if="data.top.ips" title="Busiest addresses" :rows="data.top.ips" :total="t.requests">
          <template #title>Busiest addresses <span v-if="edgeShare > 50" class="text-xs font-normal text-contour-ink">· mostly Cloudflare edges</span></template>
        </TopList>
        <TopList title="Referrers" :rows="data.top.refs" empty="No outside sites linked here in this range." />
        <TopList title="Attack probes" :rows="data.top.probes" tone="out" :total="t.requests" empty="No scans for .env, .git, wp-login and the like." />
        <TopList v-if="t.nginx_errors" title="nginx errors" :rows="data.top.nginx" tone="out" :mono="false" class="md:col-span-2 xl:col-span-3" />
      </div>

      <section class="panel" aria-labelledby="tr-sources">
        <details>
          <summary id="tr-sources" class="panel-head cursor-pointer font-medium">
            Log sources
            <span class="text-xs font-normal text-ink/65">· {{ data.sources.length }} files<template v-if="data.first_data"> · data since {{ new Date(data.first_data).toLocaleDateString() }}</template></span>
            <span v-if="data.needs_host_format || !data.has_timing || edgeShare > 50" class="ml-auto rounded-full border px-2 text-xs font-normal" :class="TONE_CLASS.warn">Can be better</span>
          </summary>
          <div class="panel-body grid grid-cols-1 gap-4 text-sm">
            <ul class="grid gap-1 font-mono text-xs">
              <li v-for="s in data.sources" :key="s.path" class="flex flex-wrap gap-x-3">
                <span class="text-ink">{{ s.path }}</span>
                <span class="text-ink/65">{{ s.kind }} · {{ s.hosts.length === 1 ? s.hosts[0] : s.hosts.length ? `${s.hosts.length} sites` : "no named site" }}</span>
                <span class="text-ink/65">{{ count(s.lines) }} lines</span>
                <span v-if="s.kind === 'access'" :class="s.has_host ? 'text-moss' : 'text-ink/65'">{{ s.has_host ? "domain ✓" : "no domain" }}</span>
                <span v-if="s.kind === 'access'" :class="s.has_timing ? 'text-moss' : 'text-ink/65'">{{ s.has_timing ? "timing ✓" : "no timing" }}</span>
              </li>
            </ul>
            <div v-if="data.needs_host_format || !data.has_timing || edgeShare > 50" class="grid gap-2">
              <p class="text-ink/70">
                <template v-if="data.needs_host_format">Some sites share one log that doesn't record the domain, so their hits are grouped under "Shared log". </template>
                <template v-if="!data.has_timing">nginx isn't logging response times, so speed and slow endpoints are empty. </template>
                <template v-if="edgeShare > 50">Most requests arrive through Cloudflare, so the logged address is Cloudflare's and "visitors" counts its edges. </template>
                A server admin can fix all of this with one nginx change: add the format below to the <span class="font-mono">http</span> block of
                <span class="font-mono">/etc/nginx/nginx.conf</span> (replacing the plain <span class="font-mono">access_log</span> line), then
                <span class="font-mono">nginx -t &amp;&amp; systemctl reload nginx</span>. Older lines keep working; new ones carry the extra fields.
              </p>
              <pre class="overflow-x-auto rounded-lg border border-ink/10 bg-panel/50 p-3 font-mono text-xs leading-relaxed text-ink/80">{{ LOG_FORMAT }}</pre>
              <button type="button" class="btn-ghost btn-sm w-fit" @click="copyFormat">Copy</button>
            </div>
            <p class="text-xs text-ink/65">Query strings are never stored and ids or tokens in paths are collapsed (<span class="font-mono">/tasks/{id}/</span>).
              Hourly figures are kept for 30 days. A burst of server errors on a domain (20+ in 5 minutes, at least 10% of its requests) notifies the server access list.</p>
          </div>
        </details>
      </section>
    </template>
  </div>
</template>
