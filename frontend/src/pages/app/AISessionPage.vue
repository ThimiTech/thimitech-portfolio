<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import StatusPill from "@/components/app/ui/StatusPill.vue";
import { pageTitle } from "@/components/app/ui/crumb";
import { confirmDialog } from "@/components/app/ui/confirm";
import { toast } from "@/components/app/ui/toast";
import { aiApi, duration, errorText, LIVE, renderAI, shipBranch, STATUS_LABEL, STATUS_TONE, type RunDetail, type RunEvent } from "@/components/app/ai/ai";

/** One Claude Code session: what it did step by step, live while it runs; talk to it, or stop it. */
const route = useRoute();
const run = ref<RunDetail | null>(null);
const events = ref<RunEvent[]>([]);
const error = ref("");
const draft = ref("");
const sending = ref(false);
const follow = ref(true);
const bottom = ref<HTMLElement | null>(null);
let timer: number | undefined;

const id = computed(() => Number(route.params.id));
const live = computed(() => !!run.value && LIVE.includes(run.value.status));
const showTools = ref(true);
const visible = computed(() => events.value.filter((e) => showTools.value || (e.kind !== "tool" && e.kind !== "tool_result")));

async function load(reset = false) {
  window.clearTimeout(timer);
  try {
    const after = reset ? 0 : events.value[events.value.length - 1]?.id ?? 0;
    const data = await aiApi.run(id.value, after);
    if (reset) events.value = data.events;
    else if (data.events.length) {
      // undelivered messages are re-sent once delivered: replace by id
      const seen = new Map(events.value.map((e, i) => [e.id, i]));
      for (const e of data.events) seen.has(e.id) ? (events.value[seen.get(e.id)!] = e) : events.value.push(e);
    }
    const grew = reset || data.events.length > 0;
    run.value = data;
    error.value = "";
    if (grew && follow.value) nextTick(() => bottom.value?.scrollIntoView({ block: "end" }));
  } catch (e) {
    error.value = errorText(e, "Couldn't load this session.");
  }
  if (run.value) timer = window.setTimeout(load, live.value ? 2000 : run.value.status === "waiting" ? 10000 : 30000);
}

async function send() {
  const text = draft.value.trim();
  if (!text || !run.value) return;
  sending.value = true;
  try {
    await aiApi.message(run.value.id, text);
    draft.value = "";
    await load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't send."));
  } finally {
    sending.value = false;
  }
}

async function stop() {
  if (!run.value || !(await confirmDialog({ title: "Stop this session?", body: "Claude stops where it is. You can send a message later to continue." })))
    return;
  try {
    await aiApi.stop(run.value.id);
    await load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't stop it."));
  }
}

const router = useRouter();
const shipping = ref(false);

/** Super admins: ship this ticket's branch (merge into the live checkout + deploy) once the session is done. */
async function ship() {
  const s = run.value?.ship;
  if (!s || !run.value) return;
  shipping.value = true;
  try {
    const op = await shipBranch(s.project, s.branch, run.value.task_key ?? s.branch, confirmDialog);
    if (op) router.push(`/app/ai/server/${s.project}?deploy=${op.id}`);
  } catch (e) {
    toast.error(errorText(e, "Couldn't start the ship."));
  } finally {
    shipping.value = false;
  }
}

function onKey(e: KeyboardEvent) {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send();
}

function toolInput(e: RunEvent) {
  try {
    return JSON.stringify(JSON.parse(e.data.input || "{}"), null, 2);
  } catch {
    return e.data.input || "";
  }
}

watch(id, () => load(true), { immediate: true });
watch(() => run.value?.title, (t) => (pageTitle.value = t ? `Claude · ${run.value?.task_key ?? t}` : ""), { immediate: true });
onBeforeUnmount(() => window.clearTimeout(timer));
</script>

<template>
  <div class="grid gap-6">
    <RouterLink to="/app/ai?tab=sessions" class="w-fit text-sm text-ink/60 hover:text-ink">← All sessions</RouterLink>
    <p v-if="error && !run" class="text-sm text-rust" role="alert">{{ error }}</p>

    <template v-if="run">
      <header class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div class="min-w-0">
          <p class="ledger-label flex items-center gap-2">
            <span class="inline-block h-1.5 w-1.5 rounded-full" :class="live ? 'animate-pulse bg-flag' : 'bg-ink/30'" aria-hidden="true" />
            Claude session · {{ run.project_name }}
          </p>
          <h1 class="mt-2 font-display text-2xl leading-tight font-medium text-ink">{{ run.title }}</h1>
          <div class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink/60">
            <StatusPill :status="STATUS_TONE[run.status]" :label="STATUS_LABEL[run.status]" />
            <RouterLink v-if="run.link" :to="run.link" class="font-medium text-river hover:underline">{{ run.task_key }}</RouterLink>
            <span v-if="run.triggered_by_name">Started by {{ run.triggered_by_name }}</span>
            <span v-if="run.model">{{ run.model }}</span>
            <span v-if="run.started_at">{{ duration(run.started_at, run.ended_at) }}</span>
            <span v-if="run.turns">{{ run.turns }} turns</span>
            <span v-if="run.cost_usd" title="What these tokens would cost on the API. Sessions run on the Claude subscription, so this is not charged.">≈ ${{ run.cost_usd }} API-equivalent</span>
          </div>
          <p v-if="run.cwd" class="mt-1 font-mono text-[11px] text-ink/45">{{ run.cwd }} · session {{ run.session_id.slice(0, 8) }}</p>
        </div>
        <div class="flex shrink-0 items-center gap-2">
          <label class="flex items-center gap-1.5 text-xs text-ink/60"><input v-model="showTools" type="checkbox" class="accent-ink" /> Tool calls</label>
          <button v-if="run.can_act && (live || run.status === 'waiting')" type="button" class="btn-danger btn-sm" @click="stop">Stop</button>
          <button v-if="run.ship?.ahead && !live" type="button" class="btn-ink btn-sm" :disabled="shipping || !!run.ship.busy" :title="`${run.ship.branch}: ${run.ship.ahead} commit(s) not live yet`" @click="ship">
            {{ run.ship.busy ? "Deploy running…" : "Ship to production" }}
          </button>
        </div>
      </header>

      <div v-if="run.status === 'waiting'" class="rounded-xl border border-contour/40 bg-contour/12 px-4 py-3 text-sm">
        <p class="font-medium text-ink">Claude is waiting for an answer</p>
        <p class="mt-1 whitespace-pre-wrap text-ink/75">{{ run.question }}</p>
        <p class="mt-1 text-xs text-ink/55">Answer below, or in a comment on the ticket.</p>
      </div>

      <ol class="grid gap-3" aria-label="Session transcript">
        <li v-for="e in visible" :key="e.id">
          <details v-if="e.kind === 'prompt'" class="rounded-xl border border-ink/10 bg-panel/60 px-4 py-2 text-sm">
            <summary class="cursor-pointer text-xs font-medium text-ink/60">Brief given to Claude</summary>
            <pre class="mt-2 max-h-96 overflow-auto font-mono text-xs whitespace-pre-wrap text-ink/75">{{ e.text }}</pre>
          </details>
          <div v-else-if="e.kind === 'message'" class="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-ink px-4 py-2 text-sm text-paper">
            <p class="text-[11px] opacity-70">{{ e.author_name }}{{ e.delivered ? "" : " · waiting to be delivered" }}</p>
            <p class="whitespace-pre-wrap">{{ e.text }}</p>
          </div>
          <div v-else-if="e.kind === 'text'" class="ai-md max-w-[95%] text-sm text-ink" v-html="renderAI(e.text)" />
          <details v-else-if="e.kind === 'tool'" class="group rounded-lg border border-ink/10 px-3 py-1.5 font-mono text-xs">
            <summary class="flex cursor-pointer items-center gap-2 text-ink/70">
              <span class="rounded bg-ink/[0.06] px-1.5 py-0.5 font-semibold text-ink">{{ e.data.name }}</span>
              <span class="truncate">{{ e.text }}</span>
            </summary>
            <pre class="mt-2 max-h-72 overflow-auto whitespace-pre-wrap text-ink/70">{{ toolInput(e) }}</pre>
          </details>
          <details v-else-if="e.kind === 'tool_result'" class="ml-4 rounded-lg px-3 py-1 font-mono text-xs" :class="e.data.is_error ? 'text-rust' : 'text-ink/55'">
            <summary class="cursor-pointer">{{ e.data.is_error ? "Error" : "Output" }} · {{ e.text.split("\n")[0]?.slice(0, 100) || "(empty)" }}</summary>
            <pre class="mt-1 max-h-72 overflow-auto whitespace-pre-wrap">{{ e.text }}</pre>
          </details>
          <div v-else-if="e.kind === 'question'" class="rounded-xl border border-contour/40 bg-contour/12 px-4 py-2 text-sm">
            <p class="text-[11px] font-semibold text-contour-ink">Question</p>
            <p class="whitespace-pre-wrap">{{ e.text }}</p>
          </div>
          <div v-else-if="e.kind === 'result'" class="rounded-xl border px-4 py-3 text-sm" :class="e.data.is_error ? 'border-rust/30 bg-rust/5' : 'border-moss/30 bg-moss/5'">
            <p class="mb-1 text-[11px] font-semibold text-ink/60">End of turn</p>
            <div class="ai-md" v-html="renderAI(e.text)" />
          </div>
          <p v-else-if="e.kind === 'error'" class="rounded-xl border border-rust/30 bg-rust/5 px-4 py-2 text-sm whitespace-pre-wrap text-rust" role="alert">{{ e.text }}</p>
          <p v-else class="text-center text-xs text-ink/45">{{ e.text }} · {{ new Date(e.created_at).toLocaleString() }}</p>
        </li>
        <li v-if="live" class="flex items-center gap-2 text-xs text-ink/50" aria-live="polite">
          <span class="h-2 w-2 animate-pulse rounded-full bg-flag" aria-hidden="true" />
          {{ run.status === "queued" ? "Waiting for a free slot…" : "Claude is working…" }}
        </li>
      </ol>
      <div ref="bottom" />

      <form v-if="run.can_act" class="panel sticky bottom-20 p-3 lg:bottom-4" @submit.prevent="send">
        <label for="run-msg" class="ledger-label mb-1.5 block">{{ live ? "Message Claude while it works" : "Continue this session" }}</label>
        <div class="flex items-end gap-2">
          <textarea id="run-msg" v-model="draft" rows="2" class="input flex-1 resize-y" maxlength="20000"
            :placeholder="run.status === 'waiting' ? 'Your answer…' : 'Instructions, corrections, follow-ups… (Ctrl+Enter to send)'" @keydown="onKey" />
          <button type="submit" class="btn-ink btn-sm h-10" :disabled="!draft.trim() || sending">Send</button>
        </div>
        <label class="mt-2 flex items-center gap-1.5 text-xs text-ink/55"><input v-model="follow" type="checkbox" class="accent-ink" /> Follow new output</label>
      </form>
    </template>
  </div>
</template>

<style scoped>
.ai-md :deep(p) { margin: 0.4rem 0; }
.ai-md :deep(ul) { list-style: disc; padding-left: 1.2rem; }
.ai-md :deep(ol) { list-style: decimal; padding-left: 1.2rem; }
.ai-md :deep(code) { font-size: 0.85em; background: rgb(0 0 0 / 0.06); padding: 0 0.25rem; border-radius: 0.25rem; }
.ai-md :deep(pre) { overflow-x: auto; background: rgb(0 0 0 / 0.06); padding: 0.6rem; border-radius: 0.5rem; font-size: 0.8rem; }
.ai-md :deep(a) { text-decoration: underline; }
.ai-md :deep(h1), .ai-md :deep(h2), .ai-md :deep(h3) { font-weight: 600; margin: 0.6rem 0 0.3rem; }
</style>
