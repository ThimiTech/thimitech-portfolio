<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import StatusPill from "../ui/StatusPill.vue";
import { confirmDialog } from "../ui/confirm";
import { toast } from "../ui/toast";
import { aiApi, DEPLOY_LABEL, DEPLOY_TONE, errorText, LIVE, shipBranch, since, STATUS_LABEL, STATUS_TONE, type TaskAI } from "./ai";

/** Claude on one issue: start a session (assigns the issue to Claude) and follow its sessions. Hidden unless the
 *  project has Claude set up and this person may use it there. */
const props = defineProps<{ taskId: number }>();
const emit = defineEmits<{ changed: [] }>();

const info = ref<TaskAI | null>(null);
const note = ref("");
const asking = ref(false);
const busy = ref(false);
let timer: number | undefined;

const live = computed(() => info.value?.runs.find((r) => LIVE.includes(r.status) || r.status === "waiting") ?? null);

async function load() {
  window.clearTimeout(timer);
  const before = info.value?.runs[0]?.status;
  try {
    info.value = await aiApi.task(props.taskId);
  } catch {
    info.value = null;
  }
  const now = info.value?.runs[0]?.status;
  if (before && now !== before) emit("changed"); // Claude moved or commented: refresh the board
  if (info.value?.runs.some((r) => LIVE.includes(r.status))) timer = window.setTimeout(load, 5000);
}

async function start() {
  busy.value = true;
  try {
    await aiApi.start({ task: props.taskId, prompt: note.value.trim() || undefined });
    toast.success("Claude is on it.");
    note.value = "";
    asking.value = false;
    emit("changed");
    await load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't start Claude."));
  } finally {
    busy.value = false;
  }
}

const router = useRouter();
const shipping = ref(false);

/** Super admins: merge Claude's branch for this ticket into the live checkout and deploy it. */
async function ship() {
  const s = info.value?.ship;
  if (!s) return;
  shipping.value = true;
  try {
    const run = await shipBranch(s.project, s.branch, s.branch.replace("claude/", "").toUpperCase(), confirmDialog);
    if (run) router.push(`/app/ai/server/${s.project}?deploy=${run.id}`);
  } catch (e) {
    toast.error(errorText(e, "Couldn't start the ship."));
  } finally {
    shipping.value = false;
  }
}

watch(() => props.taskId, load, { immediate: true });
onBeforeUnmount(() => window.clearTimeout(timer));
</script>

<template>
  <section v-if="info?.enabled && info.can_see" class="mt-4 rounded-xl border border-ink/10 text-sm" aria-labelledby="ai-box">
    <div class="flex items-center gap-2 border-b border-ink/10 px-4 py-2.5">
      <svg viewBox="0 0 24 24" class="h-3.5 w-3.5 text-flag" fill="currentColor" aria-hidden="true"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z" /></svg>
      <p id="ai-box" class="text-xs font-semibold">Claude</p>
    </div>
    <div class="space-y-2 px-4 py-3">
      <div v-for="r in info.runs.slice(0, 3)" :key="r.id" class="flex items-center gap-2">
        <StatusPill :status="STATUS_TONE[r.status]" :label="STATUS_LABEL[r.status]" />
        <RouterLink :to="`/app/ai/sessions/${r.id}`" class="min-w-0 flex-1 truncate text-xs text-river hover:underline">Session {{ since(r.created_at) }}</RouterLink>
      </div>
      <p v-if="live?.status === 'waiting'" class="rounded-lg bg-contour/12 px-3 py-2 text-xs text-ink/75">
        Claude asked: “{{ live.question }}” Reply in a comment to continue.
      </p>
      <div v-if="info.ship && (info.ship.ahead || info.ship.last)" class="space-y-1.5 rounded-lg border border-ink/10 px-3 py-2">
        <p class="text-[11px] text-ink/60">
          <span class="font-mono">{{ info.ship.branch }}</span>
          <template v-if="info.ship.ahead"> · {{ info.ship.ahead }} commit{{ info.ship.ahead === 1 ? "" : "s" }} not live yet</template>
          <template v-else> · live</template>
        </p>
        <RouterLink v-if="info.ship.last" :to="`/app/ai/server/${info.ship.project}?deploy=${info.ship.last.id}`" class="flex items-center gap-2 text-xs text-river hover:underline">
          <StatusPill :status="DEPLOY_TONE[info.ship.last.status]" :label="DEPLOY_LABEL[info.ship.last.status]" /> Last ship
        </RouterLink>
        <button v-if="info.ship.ahead" type="button" class="btn-ink btn-sm w-full" :disabled="shipping || !!info.ship.busy || !!live" @click="ship">
          {{ info.ship.busy ? "A deploy is running…" : shipping ? "Starting…" : "Ship to production" }}
        </button>
      </div>
      <template v-if="info.can_start && !live">
        <div v-if="asking" class="space-y-2">
          <label for="ai-note" class="sr-only">Note for Claude</label>
          <textarea id="ai-note" v-model="note" rows="3" class="input w-full text-sm" placeholder="Optional note: constraints, hints, where to look…" />
          <div class="flex gap-2">
            <button type="button" class="btn-ink btn-sm" :disabled="busy" @click="start">{{ busy ? "Starting…" : "Start" }}</button>
            <button type="button" class="btn-ghost btn-sm" @click="asking = false">Cancel</button>
          </div>
        </div>
        <button v-else type="button" class="btn-ghost btn-sm w-full" @click="asking = true">
          {{ info.runs.length ? "Run Claude again" : "Assign to Claude" }}
        </button>
        <p v-if="!info.runs.length && !asking" class="text-[11px] text-ink/50">Claude works the ticket in the project's code, comments as it goes and moves it when done.</p>
      </template>
    </div>
  </section>
</template>
