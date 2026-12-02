<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import StatusPill from "@/components/app/ui/StatusPill.vue";
import EmptyState from "@/components/app/ui/EmptyState.vue";
import { pageTitle } from "@/components/app/ui/crumb";
import { confirmDialog } from "@/components/app/ui/confirm";
import { toast } from "@/components/app/ui/toast";
import {
  aiApi, DEPLOY_KIND, DEPLOY_LABEL, DEPLOY_TONE, duration, errorText, shipBranch, since,
  type DeployRun, type ReadyBranch, type ServerInfo,
} from "@/components/app/ai/ai";

/** Production for one AI-enabled project (super admin): what is live, branches waiting to ship, and ship / deploy /
 *  restart with a live log. Everything runs through the server's `proj` CLI, which holds the deploy lock, backs the
 *  database up when migrations changed, health-checks the site and records it in the project's shared journal. */
const route = useRoute();
const router = useRouter();
const info = ref<ServerInfo | null>(null);
const error = ref("");
const busy = ref(false);
const selected = ref<DeployRun | null>(null);
const logEl = ref<HTMLElement | null>(null);
let infoTimer: number | undefined;
let logTimer: number | undefined;

const id = computed(() => Number(route.params.id));
const active = computed(() => info.value?.deploys.find((d) => d.status === "queued" || d.status === "running") ?? null);

async function load() {
  window.clearTimeout(infoTimer);
  try {
    info.value = await aiApi.server(id.value);
    error.value = "";
  } catch (e) {
    error.value = errorText(e, "Couldn't load the server state.");
  }
  infoTimer = window.setTimeout(load, active.value ? 4000 : 30000);
}

async function openLog(runId: number) {
  window.clearTimeout(logTimer);
  if (Number(route.query.deploy) !== runId) router.replace({ query: { ...route.query, deploy: String(runId) } });
  try {
    const run = await aiApi.deployRun(runId);
    const grew = (run.output?.length ?? 0) !== (selected.value?.output?.length ?? 0);
    selected.value = run;
    if (grew) nextTick(() => logEl.value && (logEl.value.scrollTop = logEl.value.scrollHeight));
    if (run.status === "queued" || run.status === "running") logTimer = window.setTimeout(() => openLog(runId), 1500);
    else if (info.value?.deploys.some((d) => d.id === runId && d.status !== run.status)) load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't load that log."));
  }
}

async function started(run: DeployRun | null) {
  if (!run) return;
  toast.success(`${DEPLOY_KIND[run.kind]} started.`);
  await load();
  openLog(run.id);
}

async function ship(b: ReadyBranch) {
  if (!info.value) return;
  busy.value = true;
  try {
    await started(await shipBranch(info.value.project, b.branch, b.task_key ?? b.branch, confirmDialog));
  } catch (e) {
    toast.error(errorText(e, "Couldn't start the ship."));
  } finally {
    busy.value = false;
  }
}

async function operate(kind: "deploy" | "restart") {
  if (!info.value) return;
  const ok = await confirmDialog(kind === "deploy"
    ? { title: `Deploy ${info.value.project_name}?`, body: "Rebuilds and redeploys the live checkout as it is (no merge). The service restarts for a few seconds; the database is backed up first if migrations changed since the last deploy.", confirmLabel: "Deploy", danger: true }
    : { title: `Restart ${info.value.project_name}?`, body: "Restarts the project's services without rebuilding, then waits for the health check. The site is unavailable for a few seconds.", confirmLabel: "Restart", danger: true });
  if (!ok) return;
  busy.value = true;
  try {
    await started(await (kind === "deploy" ? aiApi.deploy(info.value.project) : aiApi.restart(info.value.project)));
  } catch (e) {
    toast.error(errorText(e, `Couldn't start the ${kind}.`));
  } finally {
    busy.value = false;
  }
}

watch(id, load, { immediate: true });
watch(() => route.query.deploy, (d) => d && Number(d) !== selected.value?.id && openLog(Number(d)), { immediate: true });
watch(() => info.value?.project_name, (n) => (pageTitle.value = n ? `Server · ${n}` : ""), { immediate: true });
onBeforeUnmount(() => {
  window.clearTimeout(infoTimer);
  window.clearTimeout(logTimer);
});
</script>

<template>
  <div class="grid gap-6">
    <RouterLink to="/app/ai?tab=projects" class="w-fit text-sm text-ink/60 hover:text-ink">← Claude projects</RouterLink>
    <p v-if="error && !info" class="text-sm text-rust" role="alert">{{ error }}</p>

    <template v-if="info">
      <header class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div class="min-w-0">
          <p class="ledger-label">Production · {{ info.project_key }}</p>
          <h1 class="mt-2 font-display text-2xl leading-tight font-medium text-ink">{{ info.project_name }}</h1>
          <p class="mt-1 font-mono text-[11px] text-ink/50">{{ info.repo_path }}</p>
        </div>
        <div v-if="info.registered" class="flex shrink-0 gap-2">
          <button type="button" class="btn-ghost btn-sm" :disabled="busy || !!active" @click="operate('restart')">Restart</button>
          <button type="button" class="btn-ink btn-sm" :disabled="busy || !!active" @click="operate('deploy')">Deploy</button>
        </div>
      </header>

      <p v-if="!info.registered" class="rounded-xl border border-contour/40 bg-contour/12 px-4 py-3 text-sm">
        This checkout isn't registered with the server's <code>proj</code> tool yet, so it can't be deployed from here.
        Add its manifest on the server (server-projects skill, <code>references/adding-a-project.md</code>).
      </p>

      <p v-if="active" class="flex items-center gap-2 rounded-xl border border-sky/30 bg-sky/10 px-4 py-2 text-sm" aria-live="polite">
        <span class="h-2 w-2 animate-pulse rounded-full bg-sky" aria-hidden="true" />
        {{ DEPLOY_KIND[active.kind] }} {{ active.task_key ?? active.branch }} is {{ active.status }} (started by {{ active.started_by_name }}).
        <button type="button" class="ml-auto text-xs text-river hover:underline" @click="openLog(active.id)">Show log</button>
      </p>

      <section v-if="info.registered" class="panel" aria-labelledby="srv-ready">
        <h2 id="srv-ready" class="border-b border-ink/10 px-5 py-3 font-medium">Ready to ship</h2>
        <ul v-if="info.branches.length" class="divide-y divide-ink/10">
          <li v-for="b in info.branches" :key="b.branch" class="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-center">
            <div class="min-w-0 flex-1">
              <p class="flex flex-wrap items-center gap-2 text-sm">
                <RouterLink v-if="b.task_key" :to="`/app/projects/${info.project}/work?issue=${b.task_key}`" class="font-medium text-river hover:underline">{{ b.task_key }}</RouterLink>
                <span v-if="b.task_title" class="truncate">{{ b.task_title }}</span>
                <StatusPill v-if="b.task_status" :status="b.task_status" />
              </p>
              <p class="mt-0.5 truncate font-mono text-[11px] text-ink/55">
                {{ b.branch }} · {{ b.ahead }} commit{{ b.ahead === 1 ? "" : "s" }} · {{ b.commit }} {{ b.subject }} · {{ since(b.date) }}
              </p>
              <p v-if="b.behind" class="mt-0.5 text-[11px] text-contour-ink">{{ b.behind }} commit{{ b.behind === 1 ? "" : "s" }} behind the live branch: shipping merges them; a conflict stops it without changing anything.</p>
            </div>
            <button type="button" class="btn-ink btn-sm shrink-0" :disabled="busy || !!active" @click="ship(b)">Ship to production</button>
          </li>
        </ul>
        <p v-else class="px-5 py-4 text-sm text-ink/55">Nothing waiting: every branch on the server is already live.</p>
      </section>

      <section v-if="selected" class="panel" aria-labelledby="srv-log">
        <div class="flex flex-wrap items-center gap-2 border-b border-ink/10 px-5 py-3">
          <h2 id="srv-log" class="font-medium">{{ DEPLOY_KIND[selected.kind] }} {{ selected.task_key ?? selected.branch }}</h2>
          <StatusPill :status="DEPLOY_TONE[selected.status]" :label="DEPLOY_LABEL[selected.status]" />
          <span class="text-xs text-ink/55">by {{ selected.started_by_name }} · {{ duration(selected.created_at, selected.ended_at) }}</span>
          <span v-if="selected.commit && selected.status === 'succeeded'" class="font-mono text-xs text-ink/55">live: {{ selected.commit }}</span>
          <button type="button" class="ml-auto text-xs text-ink/55 hover:text-ink" @click="selected = null; router.replace({ query: {} })">Close</button>
        </div>
        <pre ref="logEl" class="max-h-[28rem] overflow-auto px-5 py-3 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-ink/80">{{ selected.output || "Starting…" }}</pre>
      </section>

      <section v-if="info.registered" class="panel" aria-labelledby="srv-state">
        <h2 id="srv-state" class="border-b border-ink/10 px-5 py-3 font-medium">What's live and who's working</h2>
        <pre class="max-h-96 overflow-auto px-5 py-3 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-ink/75">{{ info.status }}</pre>
      </section>

      <section class="panel relative overflow-x-auto" aria-labelledby="srv-history">
        <h2 id="srv-history" class="border-b border-ink/10 px-5 py-3 font-medium">Recent operations</h2>
        <table v-if="info.deploys.length" class="ledger-table w-full text-sm">
          <thead><tr><th>What</th><th>Status</th><th>By</th><th>When</th><th>Took</th><th><span class="sr-only">Log</span></th></tr></thead>
          <tbody>
            <tr v-for="d in info.deploys" :key="d.id">
              <td>{{ DEPLOY_KIND[d.kind] }} <span class="font-mono text-xs text-ink/60">{{ d.task_key ?? d.branch }}</span></td>
              <td><StatusPill :status="DEPLOY_TONE[d.status]" :label="DEPLOY_LABEL[d.status]" /></td>
              <td>{{ d.started_by_name }}</td>
              <td>{{ since(d.created_at) }}</td>
              <td>{{ duration(d.created_at, d.ended_at) }}</td>
              <td class="text-right"><button type="button" class="btn-ghost btn-sm" @click="openLog(d.id)">Log</button></td>
            </tr>
          </tbody>
        </table>
        <EmptyState v-else title="No operations yet" hint="Ships, deploys and restarts started here appear with their logs." />
      </section>
    </template>
  </div>
</template>
