<script setup lang="ts">
import { computed } from "vue";
import ResourceMeter from "./ResourceMeter.vue";
import TrendChart from "./TrendChart.vue";
import { ago, bytes, pct, span, type Live, type Point } from "./server";

const props = defineProps<{ live: Live; points: Point[] }>();
const hours = defineModel<number>("hours", { required: true });
defineEmits<{ changed: [] }>();

const h = computed(() => props.live.host);
const mem = computed(() => h.value.memory);
const root = computed(() => h.value.disks.find((d) => d.mount === "/") ?? h.value.disks[0]);
const stall = computed(() => h.value.pressure.memory.some?.avg60 ?? 0);
const times = computed(() => props.points.map((p) => p.at));
const GB = 1024 ** 3;
const RANGES = [6, 24, 72, 168];
const OP: Record<string, string> = { start: "started", stop: "stopped", restart: "restarted", reload: "reloaded", kill_ai: "force-stopped" };
</script>

<template>
  <div class="grid grid-cols-1 gap-6">
    <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <ResourceMeter label="CPU" :value="pct(h.cpu_pct)" :fraction="h.cpu_pct / 100" :detail="`Load ${h.load.map((l) => l.toFixed(2)).join(' · ')} on ${h.cpus} cores`" />
      <ResourceMeter label="Memory" :value="bytes(mem.used)" :fraction="mem.used / mem.total"
        :detail="`of ${bytes(mem.total)} · ${bytes(mem.available)} free${mem.swap_total ? ` · swap ${bytes(mem.swap_used)}` : ' · no swap'}`" />
      <ResourceMeter v-if="root" :label="`Disk ${root.mount}`" :value="pct((root.used / root.total) * 100)" :fraction="root.used / root.total"
        :detail="`${bytes(root.free)} free of ${bytes(root.total)}`" />
      <ResourceMeter label="Waiting on memory" :value="pct(stall, 1)" :fraction="stall / 100" :tone="stall >= 20 ? 'bad' : stall >= 5 ? 'warn' : 'good'"
        :detail="`Share of the last minute tasks stalled · CPU ${pct(h.pressure.cpu.some?.avg60 ?? 0, 1)} · disk ${pct(h.pressure.io.some?.avg60 ?? 0, 1)}`" />
    </div>

    <section class="panel" aria-labelledby="ov-trends">
      <div class="panel-head flex-wrap">
        <h2 id="ov-trends" class="font-medium">Trends</h2>
        <div class="flex gap-1" role="group" aria-label="Time range">
          <button v-for="r in RANGES" :key="r" type="button" class="rounded-full px-2.5 py-1 text-xs" :aria-pressed="hours === r"
            :class="hours === r ? 'bg-ink text-paper' : 'text-ink/60 hover:bg-panel'" @click="hours = r">
            {{ r < 48 ? `${r} h` : `${r / 24} d` }}
          </button>
        </div>
      </div>
      <div class="panel-body grid gap-8 lg:grid-cols-2">
        <TrendChart class="lg:col-span-2" title="Memory in use, and how much of it is Claude" :times="times"
          :max="(points[points.length - 1]?.mem_total ?? mem.total)"
          :series="[{ label: 'Server', color: 'var(--color-chart-in)', values: points.map((p) => p.mem_used) },
                    { label: 'Claude', color: 'var(--color-chart-out)', values: points.map((p) => p.ai_mem) }]"
          :format="(v) => `${(v / GB).toFixed(1)} GB`" />
        <TrendChart title="CPU (average over each 5 minutes)" :times="times" :max="100"
          :series="[{ label: 'CPU', color: 'var(--color-chart-in)', values: points.map((p) => p.cpu_pct) }]" :format="(v) => `${v.toFixed(0)}%`" />
        <TrendChart title="Stalls: tasks waiting on memory" :times="times" :max="Math.max(10, ...points.map((p) => p.mem_pressure))"
          :series="[{ label: 'Memory stalls', color: 'var(--color-chart-out)', values: points.map((p) => p.mem_pressure) }]" :format="(v) => `${v.toFixed(1)}%`" />
      </div>
    </section>

    <section class="panel" aria-labelledby="ov-procs">
      <div class="panel-head">
        <h2 id="ov-procs" class="font-medium">Heaviest processes</h2>
        <span class="text-xs text-ink/50">Up {{ span(h.uptime) }}</span>
      </div>
      <div class="relative overflow-x-auto">
        <table class="ledger-table min-w-[640px]">
          <thead><tr><th>Process</th><th>Service</th><th class="text-right">Memory</th><th class="text-right">CPU</th><th class="text-right">Running</th></tr></thead>
          <tbody>
            <tr v-for="p in live.processes" :key="p.pid">
              <td class="max-w-[22rem]">
                <p class="font-medium text-ink">{{ p.name }} <span class="readout text-[11px] font-normal text-ink/45">#{{ p.pid }}</span></p>
                <p class="truncate font-mono text-[11px] text-ink/50" :title="p.command">{{ p.command }}</p>
              </td>
              <td class="font-mono text-xs text-ink/70">{{ p.unit || "—" }}</td>
              <td class="readout text-right">{{ bytes(p.memory) }}</td>
              <td class="readout text-right">{{ pct(p.cpu_pct, 1) }}</td>
              <td class="readout text-right text-ink/60">{{ span(p.age) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="live.actions.length" class="panel" aria-labelledby="ov-actions">
      <h2 id="ov-actions" class="panel-head font-medium">Recent operations</h2>
      <ul class="divide-y divide-dashed divide-ink/10">
        <li v-for="a in live.actions" :key="a.id" class="flex flex-wrap items-baseline gap-x-2 px-5 py-2 text-sm">
          <span class="font-medium">{{ a.user_name ?? "Someone" }}</span>
          <span class="text-ink/60">{{ OP[a.operation] ?? a.operation }}</span>
          <span class="font-mono text-xs">{{ a.unit }}</span>
          <span v-if="!a.succeeded" class="text-xs text-rust">· refused: {{ a.output || "no detail" }}</span>
          <span class="ml-auto text-xs text-ink/45">{{ ago(a.created_at) }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>
