<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { confirmDialog } from "@/components/app/ui/confirm";
import { toast } from "@/components/app/ui/toast";
import { aiApi, errorText } from "@/components/app/ai/ai";
import ResourceMeter from "./ResourceMeter.vue";
import TrendChart from "./TrendChart.vue";
import { ago, bytes, pct, serverApi, span, TONE_CLASS, type AISession, type Limits, type Live, type Point } from "./server";

const props = defineProps<{ live: Live; points: Point[] }>();
const emit = defineEmits<{ changed: [] }>();
const ai = computed(() => props.live.ai);
const MB = 1024 ** 2;
const cap = computed(() => ai.value.limits.memory_max_mb * MB);

/** Did Claude coincide with the server stalling? Judged from the 5-minute samples on screen. */
const impact = computed(() => {
  const pts = props.points;
  if (pts.length < 3) return null;
  const stalled = pts.filter((p) => p.mem_pressure >= 5 || p.io_pressure >= 10);
  const withClaude = stalled.filter((p) => p.ai_running > 0);
  const peak = pts.reduce((a, p) => (p.ai_mem > a.ai_mem ? p : a), pts[0]!);
  const busy = pts.filter((p) => p.ai_running > 0);
  const avgStall = (list: Point[]) => (list.length ? list.reduce((s, p) => s + p.mem_pressure, 0) / list.length : 0);
  return {
    samples: pts.length, stalled: stalled.length, withClaude: withClaude.length,
    peak: peak.ai_mem, peakShare: peak.mem_total ? peak.ai_mem / peak.mem_total : 0, peakAt: peak.at,
    stallBusy: avgStall(busy), stallIdle: avgStall(pts.filter((p) => p.ai_running === 0)), busyShare: busy.length / pts.length,
  };
});
const verdict = computed(() => {
  const i = impact.value;
  if (!i) return null;
  if (!i.stalled) return { tone: "good" as const, text: "No stalls in this window. Claude isn't slowing the server down." };
  if (i.withClaude / i.stalled >= 0.6 && i.stallBusy > i.stallIdle * 2)
    return { tone: "bad" as const, text: `${i.withClaude} of ${i.stalled} stalls happened while Claude was working. Lower the limits below or run fewer sessions at once.` };
  if (i.withClaude) return { tone: "warn" as const, text: `${i.withClaude} of ${i.stalled} stalls overlapped a Claude session; the rest had other causes (see the heaviest services).` };
  return { tone: "good" as const, text: `${i.stalled} stall(s), none while Claude was working: look at the other services.` };
});

function idleFor(s: AISession) {
  return s.last_activity ? (Date.now() - new Date(s.last_activity).getTime()) / 1000 : 0;
}

async function stop(s: AISession) {
  if (!(await confirmDialog({ title: `Stop "${s.title}"?`, body: "Claude stops where it is. A session can be continued later from its page.", confirmLabel: "Stop", danger: true }))) return;
  try {
    await (s.kind === "agent" ? aiApi.stop(s.id) : aiApi.stopChat(s.id));
    toast.success("Asked it to stop. If it's still listed in a minute, force-stop it.");
    window.setTimeout(() => emit("changed"), 2500);
  } catch (e) {
    toast.error(errorText(e, "Couldn't stop it."));
  }
}
async function kill(body: { kind: "agent" | "chat"; id: number } | { scope: string }, what: string) {
  if (!(await confirmDialog({ title: `Force-stop ${what}?`, body: "Kills its processes at once (builds and tests included). Unsaved work in its worktree stays on disk, but the session is marked failed.", confirmLabel: "Force-stop", danger: true }))) return;
  try {
    const a = await serverApi.killAI(body);
    if (a.succeeded) toast.success("Stopped.");
    else toast.info(a.output || "Nothing was running.");
    emit("changed");
  } catch (e) {
    toast.error(errorText(e, "Couldn't stop it."));
  }
}

// limits
const form = reactive<Limits>({ ...props.live.ai.limits });
const saving = ref(false);
const dirty = computed(() => (Object.keys(form) as (keyof Limits)[]).some((k) => form[k] !== ai.value.limits[k]));
watch(() => props.live.ai.limits, (l) => !dirty.value && Object.assign(form, l));
async function save() {
  saving.value = true;
  try {
    Object.assign(form, await serverApi.setLimits({ ...form }));
    toast.success("Limits saved. New sessions use them; running ones keep theirs until they finish.");
    emit("changed");
  } catch (e) {
    toast.error(errorText(e, "Couldn't save the limits."));
  } finally {
    saving.value = false;
  }
}
const FIELDS: { key: keyof Limits; label: string; hint: string; unit?: string }[] = [
  { key: "memory_max_mb", label: "All of Claude together", hint: "Sessions and chats share this. At the cap the kernel frees their file cache, then stops their biggest process.", unit: "MB" },
  { key: "run_memory_max_mb", label: "One session", hint: "Claude plus the builds and tests it runs.", unit: "MB" },
  { key: "min_free_mb", label: "Keep free for the sites", hint: "New sessions and chats wait while less than this is free.", unit: "MB" },
  { key: "cpu_weight", label: "CPU and disk share", hint: "Against the websites' 100. Claude only gets more when the sites don't need it." },
  { key: "max_parallel_runs", label: "Sessions at once", hint: "More queue and start as others finish." },
  { key: "max_parallel_chats", label: "Chat answers at once", hint: "Each answer starts a small Claude process for a few seconds." },
];
</script>

<template>
  <div class="grid grid-cols-1 gap-6">
    <p v-if="!ai.isolated" class="rounded-xl border border-contour/40 bg-contour/12 px-4 py-3 text-sm text-ink/80">
      <span class="font-medium text-ink">Claude isn't isolated on this machine.</span>
      Sessions run inside the website's own service: they share its memory, aren't capped, and stop whenever the site restarts.
      Isolation turns on by itself when the workspace runs as root under systemd (the production server); set <code>AI_ISOLATION=on</code> to force it.
    </p>

    <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <ResourceMeter label="Claude memory" :value="bytes(ai.memory)" :fraction="ai.isolated ? ai.memory / cap : ai.memory / live.host.memory.total"
        :detail="ai.isolated ? `of a ${bytes(cap, 0)} cap${ai.oom_kills ? ` · capped ${ai.oom_kills}× so far` : ''}` : `${pct((ai.memory / live.host.memory.total) * 100)} of the server`" />
      <ResourceMeter label="Claude CPU" :value="pct(ai.cpu_pct, 1)" :fraction="ai.cpu_pct == null ? null : ai.cpu_pct / (live.host.cpus * 100)"
        :detail="`Share ${ai.limits.cpu_weight} vs the sites' 100`" />
      <ResourceMeter label="Sessions running" :value="`${ai.sessions.filter((s) => s.kind === 'agent').length} / ${ai.limits.max_parallel_runs}`"
        :fraction="ai.sessions.filter((s) => s.kind === 'agent').length / ai.limits.max_parallel_runs" tone="good"
        :detail="`${ai.queued} queued · ${ai.waiting} waiting for an answer`" />
      <ResourceMeter label="New sessions" :value="ai.memory_ok ? 'Allowed' : 'Waiting'" :fraction="null" :tone="ai.memory_ok ? 'good' : 'warn'"
        :detail="ai.deferred_at ? `Last held back for memory ${ago(ai.deferred_at)}` : `Held back below ${bytes(ai.limits.min_free_mb * MB, 0)} free`" />
    </div>

    <section class="panel" aria-labelledby="cl-impact">
      <h2 id="cl-impact" class="panel-head font-medium">Is Claude slowing the server?</h2>
      <div class="panel-body grid gap-5">
        <p v-if="verdict" class="flex items-start gap-3 text-sm">
          <span class="mt-0.5 shrink-0 rounded-full border px-2 text-[11px] leading-5 font-medium" :class="TONE_CLASS[verdict.tone]">{{ { good: "No", warn: "Partly", bad: "Yes" }[verdict.tone] }}</span>
          <span class="text-ink/80">{{ verdict.text }}</span>
        </p>
        <dl v-if="impact" class="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
          <div><dt class="ledger-label">Peak Claude memory</dt><dd class="readout mt-1 text-lg">{{ bytes(impact.peak) }}</dd><dd class="text-xs text-ink/50">{{ pct(impact.peakShare * 100) }} of the server</dd></div>
          <div><dt class="ledger-label">Claude busy</dt><dd class="readout mt-1 text-lg">{{ pct(impact.busyShare * 100) }}</dd><dd class="text-xs text-ink/50">of the samples</dd></div>
          <div><dt class="ledger-label">Stalls while busy</dt><dd class="readout mt-1 text-lg">{{ pct(impact.stallBusy, 1) }}</dd><dd class="text-xs text-ink/50">avg memory wait</dd></div>
          <div><dt class="ledger-label">Stalls while idle</dt><dd class="readout mt-1 text-lg">{{ pct(impact.stallIdle, 1) }}</dd><dd class="text-xs text-ink/50">avg memory wait</dd></div>
        </dl>
        <TrendChart title="Claude's memory" :times="points.map((p) => p.at)" :height="110" :max="ai.isolated ? cap : undefined"
          :series="[{ label: 'Claude', color: 'var(--color-chart-out)', values: points.map((p) => p.ai_mem) }]"
          :format="(v) => bytes(v)" />
      </div>
    </section>

    <section class="panel" aria-labelledby="cl-running">
      <div class="panel-head"><h2 id="cl-running" class="font-medium">Working now</h2><span class="text-xs text-ink/50">{{ ai.sessions.length }} running</span></div>
      <ul class="divide-y divide-dashed divide-ink/10">
        <li v-for="s in ai.sessions" :key="`${s.kind}-${s.id}`" class="grid gap-3 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:px-5">
          <div class="min-w-0">
            <p class="flex flex-wrap items-center gap-2 text-sm">
              <span class="rounded bg-ink/[0.05] px-1.5 text-[11px] text-ink/60">{{ s.kind === "agent" ? "Session" : "Chat" }}</span>
              <RouterLink v-if="s.link" :to="s.link" class="truncate font-medium text-ink hover:underline">{{ s.title }}</RouterLink>
              <span v-else class="truncate font-medium">{{ s.title }}</span>
              <span v-if="s.task_key" class="text-xs text-river">{{ s.task_key }}</span>
              <span v-if="idleFor(s) > 1200" class="rounded-full border px-2 text-[11px] leading-5" :class="TONE_CLASS.warn">No output for {{ span(idleFor(s)) }}</span>
              <span v-if="s.oom_kills" class="rounded-full border px-2 text-[11px] leading-5" :class="TONE_CLASS.bad">Hit its memory cap</span>
            </p>
            <div class="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
              <div v-if="s.limit" class="h-1 w-28 overflow-hidden rounded-full bg-ink/10" aria-hidden="true">
                <div class="h-full rounded-full" :class="(s.memory ?? 0) / s.limit > 0.8 ? 'bg-rust' : 'bg-ink/60'" :style="{ width: `${Math.min(100, ((s.memory ?? 0) / s.limit) * 100)}%` }" />
              </div>
              <span class="readout">{{ bytes(s.memory) }}<span v-if="s.limit" class="text-ink/45"> / {{ bytes(s.limit, 0) }}</span></span>
              <span class="readout text-ink/55">CPU {{ pct(s.cpu_pct, 1) }}</span>
              <span class="readout text-ink/55">{{ s.tasks ?? 0 }} processes</span>
              <span class="text-ink/45">{{ s.project }}<template v-if="s.started_at"> · {{ ago(s.started_at).replace(" ago", "") }}</template></span>
            </div>
          </div>
          <div class="flex gap-1.5 sm:justify-end">
            <button type="button" class="btn-ghost btn-sm" @click="stop(s)">Stop</button>
            <button type="button" class="btn-danger btn-sm" @click="kill({ kind: s.kind, id: s.id }, `“${s.title}”`)">Force-stop</button>
          </div>
        </li>
        <li v-for="o in ai.orphans" :key="o.scope" class="flex flex-wrap items-center gap-3 px-4 py-3 text-sm sm:px-5">
          <span class="rounded-full border px-2 text-[11px] leading-5" :class="TONE_CLASS.warn">Left over</span>
          <span class="font-mono text-xs">{{ o.scope }}</span>
          <span class="readout text-xs">{{ bytes(o.memory) }} · {{ o.tasks }} processes</span>
          <button type="button" class="btn-danger btn-sm ml-auto" @click="kill({ scope: o.scope }, o.scope)">Kill</button>
        </li>
        <li v-if="!ai.sessions.length && !ai.orphans.length" class="px-5 py-8 text-center text-sm text-ink/50">Claude isn't working on anything right now.</li>
      </ul>
    </section>

    <section v-if="ai.others.length" class="panel" aria-labelledby="cl-others">
      <h2 id="cl-others" class="panel-head font-medium">Other Claude Code on this server</h2>
      <p class="px-5 pt-3 text-xs text-ink/55">Started by people in a terminal or an editor, not by the workspace. Shown for the memory they use; they are theirs to close.</p>
      <ul class="divide-y divide-dashed divide-ink/10">
        <li v-for="o in ai.others" :key="o.pid" class="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-2.5 text-sm">
          <span class="readout font-medium">{{ bytes(o.memory) }}</span>
          <span class="readout text-xs text-ink/55">{{ o.tasks }} processes · CPU {{ pct(o.cpu_pct, 1) }} · {{ span(o.age) }}</span>
          <span class="min-w-0 flex-1 truncate font-mono text-[11px] text-ink/45" :title="o.command">#{{ o.pid }} {{ o.command }}</span>
        </li>
      </ul>
    </section>

    <section class="panel" aria-labelledby="cl-limits">
      <div class="panel-head"><h2 id="cl-limits" class="font-medium">Limits</h2><span class="text-xs text-ink/50">Applied to new sessions</span></div>
      <form class="panel-body grid gap-4 sm:grid-cols-2 lg:grid-cols-3" @submit.prevent="save">
        <label v-for="f in FIELDS" :key="f.key" class="field">
          <span class="text-sm font-medium text-ink">{{ f.label }}</span>
          <span class="flex items-center gap-2">
            <input v-model.number="form[f.key]" type="number" min="0" step="1" class="input readout" required />
            <span v-if="f.unit" class="text-xs text-ink/50">{{ f.unit }}</span>
          </span>
          <span class="text-xs text-ink/50">{{ f.hint }}</span>
        </label>
        <div class="flex items-center gap-3 sm:col-span-2 lg:col-span-3">
          <button type="submit" class="btn-ink btn-sm" :disabled="!dirty || saving">{{ saving ? "Saving…" : "Save limits" }}</button>
          <button v-if="dirty" type="button" class="btn-ghost btn-sm" @click="Object.assign(form, ai.limits)">Undo</button>
        </div>
      </form>
    </section>
  </div>
</template>
