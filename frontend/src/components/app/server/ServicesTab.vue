<script setup lang="ts">
import { computed, ref } from "vue";
import Modal from "@/components/app/ui/Modal.vue";
import { confirmDialog } from "@/components/app/ui/confirm";
import { toast } from "@/components/app/ui/toast";
import { errorText } from "@/components/app/ai/ai";
import TrendChart from "./TrendChart.vue";
import { ago, bytes, pct, serverApi, TONE_CLASS, unitLabel, unitTone, type Point, type Unit } from "./server";

const props = defineProps<{ live: { services: Unit[]; host: { memory: { total: number } } } }>();
const emit = defineEmits<{ changed: [] }>();

const query = ref("");
const filter = ref<"all" | "problems" | "stopped">("all");
const sort = ref<"memory" | "cpu" | "name">("memory");
const busy = ref<string | null>(null);

const rows = computed(() => {
  const q = query.value.trim().toLowerCase();
  let list = props.live.services.filter((u) => !q || `${u.unit} ${u.description} ${u.project}`.toLowerCase().includes(q));
  if (filter.value === "problems") list = list.filter((u) => unitTone(u) === "bad" || unitTone(u) === "warn");
  if (filter.value === "stopped") list = list.filter((u) => u.state !== "active");
  const by = { memory: (u: Unit) => -u.memory, cpu: (u: Unit) => -(u.cpu_pct ?? 0), name: () => 0 }[sort.value];
  return [...list].sort((a, b) => by(a) - by(b) || a.unit.localeCompare(b.unit));
});
const counts = computed(() => ({
  all: props.live.services.length,
  problems: props.live.services.filter((u) => ["bad", "warn"].includes(unitTone(u))).length,
  stopped: props.live.services.filter((u) => u.state !== "active").length,
}));
const heaviest = computed(() => Math.max(1, ...props.live.services.map((u) => u.memory)));

const COPY: Record<string, { title: (u: Unit) => string; body: (u: Unit) => string; label: string; danger: boolean }> = {
  restart: { title: (u) => `Restart ${u.unit}?`, label: "Restart", danger: true,
    body: (u) => u.own ? "This is the workspace itself: the page reconnects after a few seconds." : `${u.description || u.unit} is unavailable for a few seconds while it restarts.` },
  stop: { title: (u) => `Stop ${u.unit}?`, label: "Stop", danger: true,
    body: (u) => `${u.description || u.unit} stops serving until someone starts it again.${u.enabled === "enabled" ? " It still starts on the next reboot." : ""}` },
  start: { title: (u) => `Start ${u.unit}?`, label: "Start", danger: false, body: (u) => u.description || "" },
  reload: { title: (u) => `Reload ${u.unit}?`, label: "Reload", danger: false, body: () => "Re-reads its configuration without dropping connections." },
};

async function operate(u: Unit, op: string) {
  const c = COPY[op]!;
  if (!(await confirmDialog({ title: c.title(u), body: c.body(u), confirmLabel: c.label, danger: c.danger }))) return;
  busy.value = u.unit;
  try {
    const a = await serverApi.operate(u.unit, op);
    if (a.succeeded) toast.success(`${c.label} requested for ${u.unit}.`);
    else toast.error(`systemd refused: ${a.output || "no detail"}`);
    window.setTimeout(() => emit("changed"), 1500);
  } catch (e) {
    toast.error(errorText(e, `Couldn't ${op} ${u.unit}.`));
  } finally {
    busy.value = null;
  }
}

// detail: log + this unit's memory/CPU history
const open = ref<Unit | null>(null);
const log = ref("");
const history = ref<Point[]>([]);
async function show(u: Unit) {
  open.value = u;
  log.value = "Loading…";
  history.value = [];
  const [l, h] = await Promise.allSettled([serverApi.logs(u.unit), serverApi.history(24, u.unit)]);
  log.value = l.status === "fulfilled" ? l.value.text || "(no log lines)" : "Couldn't read the log.";
  if (h.status === "fulfilled") history.value = h.value.points;
}
const MB = 1024 ** 2;
</script>

<template>
  <div class="grid grid-cols-1 gap-4">
    <div class="flex flex-wrap items-center gap-2">
      <input v-model="query" type="search" class="input max-w-xs" placeholder="Filter by name or project" aria-label="Filter services" />
      <div class="flex gap-1" role="group" aria-label="Show">
        <button v-for="f in (['all', 'problems', 'stopped'] as const)" :key="f" type="button" class="rounded-full px-3 py-1.5 text-xs"
          :aria-pressed="filter === f" :class="filter === f ? 'bg-flag/12 font-semibold text-flag' : 'text-ink/70 hover:bg-panel'" @click="filter = f">
          {{ { all: "All", problems: "Needs attention", stopped: "Not running" }[f] }} <span class="readout opacity-70">{{ counts[f] }}</span>
        </button>
      </div>
      <label class="ml-auto flex items-center gap-2 text-xs text-ink/70">Sort
        <select v-model="sort" class="input w-auto py-1 text-xs"><option value="memory">Memory</option><option value="cpu">CPU</option><option value="name">Name</option></select>
      </label>
    </div>

    <ul class="panel divide-y divide-ink/10" aria-label="Services">
      <li v-for="u in rows" :key="u.unit" class="grid grid-cols-1 gap-3 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:px-5">
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-2">
            <span class="rounded-full border px-2 text-xs leading-5 font-medium" :class="TONE_CLASS[unitTone(u)]">{{ unitLabel(u) }}</span>
            <button type="button" class="truncate font-mono text-sm font-medium text-ink hover:underline" @click="show(u)">{{ u.unit }}</button>
            <span v-if="u.project" class="rounded bg-ink/[0.05] px-1.5 text-xs text-ink/70">{{ u.project }}</span>
            <span v-if="u.own" class="text-xs text-ink/65">this workspace</span>
          </div>
          <p class="mt-0.5 truncate text-xs text-ink/65">
            {{ u.description }}<template v-if="u.state === 'active' && u.since"> · up {{ ago(u.since).replace(" ago", "") }}</template>
            <template v-else-if="u.since"> · since {{ ago(u.since) }}</template>
            <span v-if="u.restarts" :class="u.restarts > 3 ? 'text-contour-ink' : ''"> · {{ u.restarts }} restart{{ u.restarts === 1 ? "" : "s" }}</span>
          </p>
          <div v-if="u.state === 'active'" class="mt-2 flex items-center gap-3 text-xs">
            <div class="h-1 w-24 overflow-hidden rounded-full bg-ink/10 sm:w-40" aria-hidden="true">
              <div class="h-full rounded-full bg-ink/60" :style="{ width: `${Math.max(2, (u.memory / heaviest) * 100)}%` }" />
            </div>
            <span class="readout text-ink/80">{{ bytes(u.memory) }}</span>
            <span class="readout text-ink/65">CPU {{ pct(u.cpu_pct, 1) }}</span>
            <span class="readout text-ink/65">{{ u.tasks }} tasks</span>
          </div>
        </div>
        <div class="flex flex-wrap gap-1.5 sm:justify-end">
          <button v-if="u.state !== 'active'" type="button" class="btn-ink btn-sm" :disabled="busy === u.unit" @click="operate(u, 'start')">Start</button>
          <template v-else>
            <button v-if="u.can_reload" type="button" class="btn-ghost btn-sm" :disabled="busy === u.unit" @click="operate(u, 'reload')">Reload</button>
            <button type="button" class="btn-ghost btn-sm" :disabled="busy === u.unit" @click="operate(u, 'restart')">Restart</button>
            <button type="button" class="btn-danger btn-sm" :disabled="busy === u.unit || u.protected"
              :title="u.protected ? 'The workspace needs this service: restart it instead.' : ''" @click="operate(u, 'stop')">Stop</button>
          </template>
          <button type="button" class="btn-ghost btn-sm" @click="show(u)">Log</button>
        </div>
      </li>
      <li v-if="!rows.length" class="px-5 py-10 text-center text-sm text-ink/65">No services match.</li>
    </ul>

    <Modal :open="!!open" :title="open?.unit ?? ''" width="max-w-3xl" @close="open = null">
      <div v-if="open" class="grid grid-cols-1 gap-5">
        <p class="text-sm text-ink/70">{{ open.description }}<span v-if="open.pid" class="readout text-ink/65"> · main PID {{ open.pid }}</span></p>
        <TrendChart title="Memory, last 24 hours" :times="history.map((p) => p.at)" :height="110"
          :series="[{ label: 'Memory', color: 'var(--color-chart-in)', values: history.map((p) => p.unit?.[0] ?? null) }]"
          :format="(v) => `${Math.round(v / MB)} MB`" />
        <TrendChart title="CPU, last 24 hours" :times="history.map((p) => p.at)" :height="90"
          :series="[{ label: 'CPU', color: 'var(--color-chart-in)', values: history.map((p) => p.unit?.[1] ?? null) }]"
          :format="(v) => `${v.toFixed(1)}%`" />
        <div>
          <p class="ledger-label mb-1.5">Recent log</p>
          <pre class="max-h-80 overflow-auto rounded-lg bg-ink px-3 py-2 font-mono text-xs leading-relaxed whitespace-pre-wrap break-all text-paper/85">{{ log }}</pre>
        </div>
      </div>
    </Modal>
  </div>
</template>
