<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import StatusPill from "@/components/app/ui/StatusPill.vue";
import { pageTitle } from "@/components/app/ui/crumb";
import { confirmDialog } from "@/components/app/ui/confirm";
import { toast } from "@/components/app/ui/toast";
import SessionSteps from "@/components/app/ai/SessionSteps.vue";
import { counts as countItems, current as currentStep, filterItems, group, type Filter } from "@/components/app/ai/transcript";
import { aiApi, duration, errorText, LIVE, renderAI, shipBranch, since, STATUS_LABEL, STATUS_TONE, type RunDetail, type RunEvent } from "@/components/app/ai/ai";

/** One Claude Code session: what it did step by step, live while it runs; talk to it, or stop it.
 *  Layout: transcript on the left, a sticky side panel with the facts (status, resources, where it works) on
 *  wide screens; on phones the facts fold into a strip under the title and the composer sits above the tab bar. */
const route = useRoute();
const router = useRouter();
const run = ref<RunDetail | null>(null);
const events = ref<RunEvent[]>([]);
const error = ref("");
const draft = ref("");
const sending = ref(false);
const filter = ref<Filter>("all");
const atBottom = ref(true);
const unseen = ref(0);
const now = ref(Date.now());
const bottom = ref<HTMLElement | null>(null);
const composer = ref<HTMLTextAreaElement | null>(null);
let timer: number | undefined;
let clock: number | undefined;
let observer: IntersectionObserver | undefined;

const id = computed(() => Number(route.params.id));
const live = computed(() => !!run.value && LIVE.includes(run.value.status));
const items = computed(() => group(events.value));
const shown = computed(() => filterItems(items.value, filter.value));
const tally = computed(() => countItems(items.value));
const doing = computed(() => (live.value ? currentStep(items.value) : null));
const lastItemKey = computed(() => items.value[items.value.length - 1]?.key);
const elapsed = computed(() => {
  void now.value;
  return run.value?.started_at ? duration(run.value.started_at, run.value.ended_at) : "";
});
const FILTERS = computed(() => [
  { id: "all" as const, label: "Everything", n: 0 },
  { id: "talk" as const, label: "Conversation", n: tally.value.talk },
  { id: "tools" as const, label: "Steps", n: tally.value.tools },
  { id: "problems" as const, label: "Problems", n: tally.value.problems },
]);

async function load(reset = false) {
  window.clearTimeout(timer);
  try {
    const after = reset ? 0 : events.value[events.value.length - 1]?.id ?? 0;
    const data = await aiApi.run(id.value, after);
    let added = 0;
    if (reset) events.value = data.events;
    else if (data.events.length) {
      // undelivered messages are re-sent once delivered: replace by id
      const seen = new Map(events.value.map((e, i) => [e.id, i]));
      for (const e of data.events) {
        if (seen.has(e.id)) events.value[seen.get(e.id)!] = e;
        else {
          events.value.push(e);
          added++;
        }
      }
    }
    run.value = data;
    error.value = "";
    if (reset) nextTick(() => toBottom("auto"));
    else if (added) {
      if (atBottom.value) nextTick(() => toBottom("smooth"));
      else unseen.value += added;
    }
  } catch (e) {
    error.value = errorText(e, "Couldn't load this session.");
  }
  if (!run.value) return;
  // a hidden tab polls slowly; coming back reloads at once (onVisible)
  const delay = document.visibilityState === "hidden" ? 30000 : live.value ? 2000 : run.value.status === "waiting" ? 10000 : 30000;
  timer = window.setTimeout(load, delay);
}

function toBottom(behavior: ScrollBehavior = "smooth") {
  bottom.value?.scrollIntoView({ block: "end", behavior });
  unseen.value = 0;
}

async function send() {
  const text = draft.value.trim();
  if (!text || !run.value) return;
  sending.value = true;
  try {
    await aiApi.message(run.value.id, text);
    draft.value = "";
    nextTick(grow);
    await load();
    nextTick(() => toBottom());
  } catch (e) {
    toast.error(errorText(e, "Couldn't send."));
  } finally {
    sending.value = false;
  }
}

async function stop() {
  if (!run.value || !(await confirmDialog({ title: "Stop this session?", body: "Claude stops where it is. You can send a message later to continue.", confirmLabel: "Stop", danger: true })))
    return;
  try {
    await aiApi.stop(run.value.id);
    await load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't stop it."));
  }
}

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
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    send();
  }
}
/** The composer grows with its text up to ~8 lines, then scrolls. */
function grow() {
  const el = composer.value;
  if (!el) return;
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
}
function answer() {
  toBottom();
  composer.value?.focus();
}
async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    toast.success("Copied.");
  } catch {
    toast.error("Couldn't copy.");
  }
}
function fmtBytes(n: number) {
  return n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(1)} GB` : `${Math.round(n / 1024 ** 2)} MB`;
}
function at(iso: string) {
  return new Date(iso).toLocaleString(undefined, { hour: "2-digit", minute: "2-digit", day: "numeric", month: "short" });
}
function onVisible() {
  if (document.visibilityState === "visible" && run.value) load();
}

watch(id, () => {
  events.value = [];
  load(true);
}, { immediate: true });
watch(() => run.value?.title, (t) => (pageTitle.value = t ? `Claude · ${run.value?.task_key ?? t}` : ""), { immediate: true });
watch(bottom, (el) => {
  observer?.disconnect();
  if (!el) return;
  observer = new IntersectionObserver(([entry]) => {
    atBottom.value = !!entry?.isIntersecting;
    if (atBottom.value) unseen.value = 0;
  }, { rootMargin: "0px 0px 160px 0px" });
  observer.observe(el);
});
onMounted(() => {
  clock = window.setInterval(() => (now.value = Date.now()), 1000);
  document.addEventListener("visibilitychange", onVisible);
});
onBeforeUnmount(() => {
  window.clearTimeout(timer);
  window.clearInterval(clock);
  observer?.disconnect();
  document.removeEventListener("visibilitychange", onVisible);
});
</script>

<template>
  <div class="grid grid-cols-1 gap-5">
    <RouterLink to="/app/ai?tab=sessions" class="w-fit text-sm text-ink/60 hover:text-ink">← All sessions</RouterLink>
    <p v-if="error && !run" class="text-sm text-rust" role="alert">{{ error }}</p>
    <div v-if="!run && !error" class="grid gap-3" aria-busy="true">
      <div class="h-8 w-2/3 animate-pulse rounded bg-ink/[0.06]" />
      <div class="h-40 animate-pulse rounded-xl bg-ink/[0.04]" />
    </div>

    <template v-if="run">
      <header class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div class="min-w-0">
          <p class="ledger-label flex items-center gap-2">
            <span class="inline-block h-1.5 w-1.5 rounded-full" :class="live ? 'animate-pulse bg-flag' : 'bg-ink/30'" aria-hidden="true" />
            Claude session · {{ run.project_name }}
          </p>
          <h1 class="mt-2 font-display text-[22px] leading-snug font-medium break-words text-ink sm:text-2xl">{{ run.title }}</h1>
          <!-- phones and tablets: the facts as a strip (the side panel takes over on wide screens) -->
          <div class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-ink/60 xl:hidden">
            <StatusPill :status="STATUS_TONE[run.status]" :label="STATUS_LABEL[run.status]" />
            <RouterLink v-if="run.link" :to="run.link" class="font-medium text-river hover:underline">{{ run.task_key }}</RouterLink>
            <span v-if="elapsed" class="readout">{{ elapsed }}</span>
            <span v-if="run.turns" class="readout">{{ run.turns }} turns</span>
            <span v-if="run.usage" class="readout">{{ fmtBytes(run.usage.memory) }}<template v-if="run.usage.limit"> / {{ fmtBytes(run.usage.limit) }}</template></span>
            <span v-if="run.model" class="truncate">{{ run.model }}</span>
          </div>
        </div>
        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <button v-if="run.can_act && (live || run.status === 'waiting')" type="button" class="btn-danger btn-sm" @click="stop">Stop</button>
          <button v-if="run.ship?.ahead && !live" type="button" class="btn-ink btn-sm" :disabled="shipping || !!run.ship.busy" :title="`${run.ship.branch}: ${run.ship.ahead} commit(s) not live yet`" @click="ship">
            {{ run.ship.busy ? "Deploy running…" : "Ship to production" }}
          </button>
        </div>
      </header>

      <div class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px] xl:items-start">
        <!-- transcript -->
        <div class="grid min-w-0 grid-cols-1 gap-4">
          <div v-if="run.status === 'waiting'" class="flex flex-col gap-2 rounded-xl border border-contour/40 bg-contour/12 px-4 py-3 text-sm sm:flex-row sm:items-start">
            <div class="min-w-0 flex-1">
              <p class="font-medium text-ink">Claude is waiting for your answer</p>
              <p class="mt-1 break-words whitespace-pre-wrap text-ink/80">{{ run.question }}</p>
            </div>
            <button v-if="run.can_act" type="button" class="btn-ink btn-sm shrink-0" @click="answer">Answer</button>
          </div>

          <div class="flex gap-1 overflow-x-auto" role="group" aria-label="Show in the transcript">
            <button v-for="f in FILTERS" :key="f.id" type="button" class="shrink-0 rounded-full px-3 py-1.5 text-xs whitespace-nowrap"
              :aria-pressed="filter === f.id" :class="filter === f.id ? 'bg-ink text-paper' : 'text-ink/60 hover:bg-panel'" @click="filter = f.id">
              {{ f.label }}<span v-if="f.n" class="readout ml-1" :class="f.id === 'problems' && filter !== f.id ? 'text-rust' : 'opacity-70'">{{ f.n }}</span>
            </button>
          </div>

          <ol class="grid gap-3" aria-label="Session transcript">
            <li v-for="it in shown" :key="it.key" class="min-w-0">
              <SessionSteps v-if="it.type === 'steps'" :steps="it.steps" :live="live" :latest="it.key === lastItemKey" />
              <template v-else>
                <details v-if="it.event.kind === 'prompt'" class="rounded-xl border border-ink/10 bg-panel/50 px-4 py-2 text-sm">
                  <summary class="cursor-pointer text-xs font-medium text-ink/60">Brief given to Claude</summary>
                  <pre class="mt-2 max-h-96 overflow-auto font-mono text-xs break-words whitespace-pre-wrap text-ink/75">{{ it.event.text }}</pre>
                </details>
                <div v-else-if="it.event.kind === 'message'" class="ml-auto w-fit max-w-[88%] rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-sm text-paper sm:max-w-[75%]">
                  <p class="mb-0.5 text-[11px] opacity-70">{{ it.event.author_name }} · {{ at(it.event.created_at) }}{{ it.event.delivered ? "" : " · waiting to be delivered" }}</p>
                  <p class="break-words whitespace-pre-wrap">{{ it.event.text }}</p>
                </div>
                <div v-else-if="it.event.kind === 'text'" class="flex gap-3">
                  <span class="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-flag/15 text-[11px] font-semibold text-flag" aria-hidden="true">C</span>
                  <div class="ai-md min-w-0 flex-1 text-sm leading-relaxed text-ink" :title="at(it.event.created_at)" v-html="renderAI(it.event.text)" />
                </div>
                <div v-else-if="it.event.kind === 'question'" class="rounded-xl border border-contour/40 bg-contour/12 px-4 py-2.5 text-sm">
                  <p class="text-[11px] font-semibold text-contour-ink">Claude asked</p>
                  <p class="break-words whitespace-pre-wrap">{{ it.event.text }}</p>
                </div>
                <div v-else-if="it.event.kind === 'result'" class="rounded-xl border px-4 py-3 text-sm" :class="it.event.data.is_error ? 'border-rust/30 bg-rust/5' : 'border-moss/30 bg-moss/5'">
                  <p class="mb-1 flex items-center gap-2 text-[11px] font-semibold text-ink/60">
                    <span :class="it.event.data.is_error ? 'text-rust' : 'text-moss'" aria-hidden="true">{{ it.event.data.is_error ? "✕" : "✓" }}</span>
                    {{ it.event.data.is_error ? "Turn ended with an error" : "End of turn" }} · {{ at(it.event.created_at) }}
                  </p>
                  <div class="ai-md min-w-0" v-html="renderAI(it.event.text)" />
                </div>
                <p v-else-if="it.event.kind === 'error'" class="rounded-xl border border-rust/30 bg-rust/5 px-4 py-2.5 text-sm break-words whitespace-pre-wrap text-rust" role="alert">{{ it.event.text }}</p>
                <p v-else class="flex items-center gap-3 text-xs text-ink/45">
                  <span class="h-px flex-1 bg-ink/10" aria-hidden="true" />{{ it.event.text }} · {{ at(it.event.created_at) }}<span class="h-px flex-1 bg-ink/10" aria-hidden="true" />
                </p>
              </template>
            </li>
            <li v-if="!shown.length" class="rounded-xl border border-dashed border-ink/15 px-4 py-8 text-center text-sm text-ink/50">
              {{ filter === "problems" ? "No problems in this session." : "Nothing here yet." }}
            </li>
            <li v-if="live" class="flex min-w-0 items-center gap-2 text-xs text-ink/55" aria-live="polite">
              <span class="h-2 w-2 shrink-0 animate-pulse rounded-full bg-flag" aria-hidden="true" />
              <template v-if="run.status === 'queued'">Waiting for a free slot (or for the server to free memory)…</template>
              <template v-else-if="doing">
                <span class="shrink-0">Running</span>
                <span class="shrink-0 font-mono font-semibold text-ink/75">{{ doing.tool?.data.name }}</span>
                <span class="min-w-0 truncate font-mono">{{ doing.tool?.text }}</span>
              </template>
              <template v-else>Claude is thinking…</template>
            </li>
          </ol>
          <div ref="bottom" class="h-px" />

          <button v-if="unseen && !atBottom" type="button" class="btn-ink btn-sm fixed bottom-40 left-1/2 z-20 -translate-x-1/2 shadow-lg lg:bottom-28" @click="toBottom()">
            ↓ {{ unseen }} new
          </button>

          <form v-if="run.can_act" class="panel sticky bottom-20 z-10 p-2.5 pr-[4.5rem] xl:pr-2.5 shadow-[0_-8px_24px_-12px_rgba(0,0,0,0.25)] lg:bottom-4" @submit.prevent="send">
            <label for="run-msg" class="sr-only">{{ run.status === "waiting" ? "Your answer" : live ? "Message Claude while it works" : "Continue this session" }}</label>
            <div class="flex items-end gap-2">
              <textarea id="run-msg" ref="composer" v-model="draft" rows="1" class="input max-h-[200px] min-h-10 flex-1 resize-none" maxlength="20000"
                :placeholder="run.status === 'waiting' ? 'Your answer…' : live ? 'Message Claude…' : 'Continue the session…'" @keydown="onKey" @input="grow" />
              <button type="submit" class="btn-ink btn-sm h-10 shrink-0" :disabled="!draft.trim() || sending">{{ sending ? "Sending…" : "Send" }}</button>
            </div>
            <p class="mt-1 hidden px-1 text-[11px] text-ink/45 sm:block">Ctrl+Enter to send · {{ live ? "delivered between Claude's steps" : "resumes the session where it stopped" }}</p>
          </form>
        </div>

        <!-- facts (wide screens) -->
        <aside class="hidden xl:sticky xl:top-20 xl:grid xl:gap-4" aria-label="Session details">
          <section class="panel p-4">
            <div class="flex items-center justify-between gap-2">
              <StatusPill :status="STATUS_TONE[run.status]" :label="STATUS_LABEL[run.status]" />
              <span v-if="elapsed" class="readout text-sm text-ink">{{ elapsed }}</span>
            </div>
            <p v-if="doing" class="mt-3 truncate font-mono text-xs text-ink/60" :title="doing.tool?.text">
              <span class="font-semibold text-ink/80">{{ doing.tool?.data.name }}</span> {{ doing.tool?.text }}
            </p>
            <dl class="mt-3 grid grid-cols-2 gap-3 text-xs">
              <div><dt class="ledger-label">Turns</dt><dd class="readout mt-0.5 text-sm text-ink">{{ run.turns || "—" }}</dd></div>
              <div><dt class="ledger-label">Steps</dt><dd class="readout mt-0.5 text-sm text-ink">{{ tally.tools }}<span v-if="tally.problems" class="text-rust"> · {{ tally.problems }} failed</span></dd></div>
              <div v-if="run.cost_usd" class="col-span-2" title="What these tokens would cost on the API. Sessions run on the Claude subscription, so this is not charged.">
                <dt class="ledger-label">API-equivalent</dt><dd class="readout mt-0.5 text-sm text-ink">≈ ${{ run.cost_usd }} <span class="text-ink/45">not charged</span></dd>
              </div>
            </dl>
          </section>

          <section v-if="run.usage" class="panel p-4" aria-label="Server resources">
            <p class="ledger-label">On the server</p>
            <p class="readout mt-1.5 text-lg text-ink">{{ fmtBytes(run.usage.memory) }}<span v-if="run.usage.limit" class="text-sm text-ink/45"> / {{ fmtBytes(run.usage.limit) }}</span></p>
            <div v-if="run.usage.limit" class="mt-2 h-1.5 overflow-hidden rounded-full bg-ink/10" role="meter" aria-label="Memory against this session's cap"
              :aria-valuenow="Math.round((run.usage.memory / run.usage.limit) * 100)" aria-valuemin="0" aria-valuemax="100">
              <div class="h-full rounded-full" :class="run.usage.memory / run.usage.limit > 0.8 ? 'bg-rust' : 'bg-ink/60'" :style="{ width: `${Math.min(100, (run.usage.memory / run.usage.limit) * 100)}%` }" />
            </div>
            <p class="mt-1.5 text-xs text-ink/55">{{ run.usage.tasks }} processes{{ run.usage.isolated ? "" : " · not isolated" }}</p>
          </section>

          <section class="panel grid gap-3 p-4 text-xs">
            <div v-if="run.link"><p class="ledger-label">Ticket</p><RouterLink :to="run.link" class="mt-0.5 block font-medium text-river hover:underline">{{ run.task_key }}</RouterLink></div>
            <div><p class="ledger-label">Project</p><p class="mt-0.5 text-ink">{{ run.project_name }}</p></div>
            <div v-if="run.triggered_by_name"><p class="ledger-label">Started by</p><p class="mt-0.5 text-ink">{{ run.triggered_by_name }} · {{ since(run.created_at) }}</p></div>
            <div v-if="run.model"><p class="ledger-label">Model</p><p class="mt-0.5 font-mono text-ink">{{ run.model }}</p></div>
            <div v-if="run.cwd">
              <p class="ledger-label">Works in</p>
              <button type="button" class="mt-0.5 w-full text-left font-mono text-[11px] break-all text-ink/70 hover:text-ink" title="Copy the path" @click="copy(run.cwd)">{{ run.cwd }}</button>
            </div>
            <div><p class="ledger-label">Session</p>
              <button type="button" class="mt-0.5 font-mono text-[11px] text-ink/70 hover:text-ink" title="Copy the session id" @click="copy(run.session_id)">{{ run.session_id.slice(0, 8) }}…</button></div>
          </section>
        </aside>
      </div>
    </template>
  </div>
</template>

<style scoped>
.ai-md :deep(p) { margin: 0.4rem 0; }
.ai-md :deep(p:first-child) { margin-top: 0; }
.ai-md :deep(ul) { list-style: disc; padding-left: 1.2rem; }
.ai-md :deep(ol) { list-style: decimal; padding-left: 1.2rem; }
.ai-md :deep(li) { margin: 0.15rem 0; }
.ai-md :deep(code) { font-size: 0.85em; background: rgb(0 0 0 / 0.06); padding: 0 0.25rem; border-radius: 0.25rem; overflow-wrap: anywhere; }
.ai-md :deep(pre) { overflow-x: auto; background: rgb(0 0 0 / 0.06); padding: 0.6rem; border-radius: 0.5rem; font-size: 0.8rem; }
.ai-md :deep(pre code) { background: none; padding: 0; }
.ai-md :deep(a) { text-decoration: underline; overflow-wrap: anywhere; }
.ai-md :deep(table) { display: block; overflow-x: auto; font-size: 0.8rem; }
.ai-md :deep(th), .ai-md :deep(td) { border: 1px solid rgb(0 0 0 / 0.1); padding: 0.2rem 0.5rem; }
.ai-md :deep(h1), .ai-md :deep(h2), .ai-md :deep(h3) { font-weight: 600; margin: 0.6rem 0 0.3rem; }
</style>
