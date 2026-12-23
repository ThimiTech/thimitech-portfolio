<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import PageHeader from "@/components/app/ui/PageHeader.vue";
import TabBar from "@/components/app/ui/TabBar.vue";
import StatusPill from "@/components/app/ui/StatusPill.vue";
import EmptyState from "@/components/app/ui/EmptyState.vue";
import { useTabQuery } from "@/components/app/ui/crumb";
import { toast } from "@/components/app/ui/toast";
import { useAuth, LEVEL_LABEL, ROLE_LABEL, type Level, type Role } from "@/stores/auth";
import {
  aiApi, duration, errorText, LIVE, MODELS, since, STATUS_LABEL, STATUS_TONE,
  type AccessRow, type Overview, type ProjectAgent, type Run, type RunStatus,
} from "@/components/app/ai/ai";

/** Claude: its profile and the server's subscription, every session, per-project set-up, and (super admin)
 *  who gets the assistant and the AI permission. */
const { user } = useAuth();
const router = useRouter();
const manage = computed(() => !!user.value?.ai?.manage);

const tabs = computed(() => [
  { id: "overview", label: "Overview" },
  { id: "sessions", label: "Sessions" },
  { id: "projects", label: "Projects" },
  ...(manage.value ? [{ id: "access", label: "Access" }, { id: "settings", label: "Settings" }] : []),
]);
const tab = useTabQuery(() => tabs.value.map((t) => t.id), "overview");

// ── overview ──
const overview = ref<Overview | null>(null);
const overviewError = ref("");
async function loadOverview() {
  try {
    overview.value = await aiApi.overview();
    overviewError.value = "";
  } catch (e) {
    overviewError.value = errorText(e, "Couldn't load Claude's status.");
  }
}
const windows = computed(() => {
  const w = overview.value?.usage?.unifiedWindows ?? {};
  const label: Record<string, string> = { five_hour: "5-hour window", seven_day: "Weekly", seven_day_opus: "Weekly (Opus)", seven_day_sonnet: "Weekly (Sonnet)" };
  return Object.entries(w).map(([k, v]) => ({
    id: k,
    label: label[k] ?? k.replace(/_/g, " "),
    pct: Math.round((v.utilization ?? 0) * 100),
    resets: v.resetsAt ? new Date(v.resetsAt * 1000) : null,
    status: v.status ?? "",
  }));
});

// ── sessions ──
const runs = ref<Run[] | null>(null);
const filter = reactive({ status: "" as "" | RunStatus, project: "" });
async function loadRuns() {
  const params: Record<string, string> = {};
  if (filter.status) params.status = filter.status;
  if (filter.project) params.project = filter.project;
  runs.value = await aiApi.runs(params).catch(() => []);
}
const active = computed(() => (runs.value ?? []).filter((r) => LIVE.includes(r.status) || r.status === "waiting"));

// ── projects ──
const projects = ref<ProjectAgent[] | null>(null);
const editing = ref<ProjectAgent | null>(null);
const saving = ref(false);
const newRun = reactive({ project: 0, prompt: "", busy: false });
async function loadProjects() {
  projects.value = await aiApi.projects().catch(() => []);
}
function edit(p: ProjectAgent) {
  editing.value = { ...p };
}
async function saveProject() {
  if (!editing.value) return;
  saving.value = true;
  const p = editing.value;
  const body: Partial<ProjectAgent> = {
    enabled: p.enabled, model: p.model, instructions: p.instructions, finish_status: p.finish_status, auto_start: p.auto_start,
  };
  if (p.can_admin) Object.assign(body, { repo_path: p.repo_path, permission_mode: p.permission_mode, allowed_tools: p.allowed_tools });
  try {
    const saved = await aiApi.saveProject(p.project, body);
    projects.value = (projects.value ?? []).map((x) => (x.project === saved.project ? saved : x));
    editing.value = null;
    toast.success(saved.enabled ? `Claude is set up on ${saved.project_name}.` : "Saved.");
  } catch (e) {
    toast.error(errorText(e, "Couldn't save."));
  } finally {
    saving.value = false;
  }
}
async function startFree() {
  if (!newRun.project || !newRun.prompt.trim()) return;
  newRun.busy = true;
  try {
    const run = await aiApi.start({ project: newRun.project, prompt: newRun.prompt });
    router.push(`/app/ai/sessions/${run.id}`);
  } catch (e) {
    toast.error(errorText(e, "Couldn't start the session."));
  } finally {
    newRun.busy = false;
  }
}

// ── access (super admin) ──
const access = ref<AccessRow[] | null>(null);
const accessQuery = ref("");
const shownAccess = computed(() => {
  const q = accessQuery.value.trim().toLowerCase();
  return (access.value ?? []).filter((r) => !q || r.name.toLowerCase().includes(q) || r.email.toLowerCase().includes(q));
});
async function loadAccess() {
  access.value = await aiApi.access().catch(() => []);
}
async function setAccess(row: AccessRow, field: "chat" | "agent", value: boolean) {
  const before = row[field];
  row[field] = value;
  try {
    await aiApi.setAccess(row.id, { [field]: value });
  } catch (e) {
    row[field] = before;
    toast.error(errorText(e, "Couldn't change access."));
  }
}

// ── settings (super admin) ──
const settings = ref<{ chat_model: string; agent_model: string; max_parallel_runs: number; agent_clearance: number } | null>(null);
async function loadSettings() {
  settings.value = await aiApi.settings().catch(() => null);
}
async function saveSettings(refresh = false) {
  if (!settings.value) return;
  try {
    settings.value = await aiApi.saveSettings({ ...settings.value, refresh_status: refresh });
    toast.success(refresh ? "Status refreshed." : "Saved.");
    if (refresh) loadOverview();
  } catch (e) {
    toast.error(errorText(e, "Couldn't save."));
  }
}

let timer: number | undefined;
function refresh() {
  window.clearTimeout(timer);
  const t = tab.value;
  const jobs: Promise<unknown>[] = [];
  if (t === "overview") jobs.push(loadOverview(), loadRuns());
  if (t === "sessions") jobs.push(loadRuns(), projects.value ? Promise.resolve() : loadProjects());
  if (t === "projects") jobs.push(loadProjects());
  if (t === "access") jobs.push(loadAccess());
  if (t === "settings") jobs.push(loadSettings());
  Promise.allSettled(jobs).then(() => {
    if (t === "overview" || t === "sessions") timer = window.setTimeout(refresh, active.value.length ? 5000 : 30000);
  });
}
watch(tab, refresh, { immediate: true });
watch(() => [filter.status, filter.project], loadRuns);
onBeforeUnmount(() => window.clearTimeout(timer));
</script>

<template>
  <div class="grid grid-cols-1 gap-6">
    <PageHeader title="Claude" description="Claude works tickets on AI-enabled projects and answers questions in the workspace, on the company's Claude subscription." />
    <TabBar v-model="tab" :tabs="tabs" label="Claude sections" id-prefix="ai" />

    <!-- ───────── overview ───────── -->
    <div v-if="tab === 'overview'" id="ai-panel-overview" role="tabpanel" aria-labelledby="ai-tab-overview" class="grid grid-cols-1 gap-5">
      <p v-if="overviewError" class="text-sm text-rust" role="alert">{{ overviewError }}</p>
      <div v-if="overview" class="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <section class="panel p-5" aria-labelledby="ai-profile">
          <div class="flex items-center gap-4">
            <span class="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-flag/15 text-flag" aria-hidden="true">
              <svg viewBox="0 0 24 24" class="h-7 w-7" fill="currentColor"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z" /></svg>
            </span>
            <div class="min-w-0">
              <h2 id="ai-profile" class="text-xl text-ink font-semibold">{{ overview.agent.name }}</h2>
              <p class="text-xs text-ink/65">AI engineer · {{ overview.agent.email }}</p>
              <p class="text-xs text-ink/65">Access level {{ LEVEL_LABEL[overview.agent.clearance as Level] }}</p>
            </div>
          </div>
          <dl class="mt-5 grid grid-cols-3 gap-3 text-center">
            <div class="rounded-xl bg-panel p-3"><dt class="text-xs text-ink/65">Working</dt><dd class="readout text-xl">{{ overview.counts.running }}</dd></div>
            <div class="rounded-xl bg-panel p-3"><dt class="text-xs text-ink/65">Waiting on you</dt><dd class="readout text-xl">{{ overview.counts.waiting }}</dd></div>
            <div class="rounded-xl bg-panel p-3"><dt class="text-xs text-ink/65">Today</dt><dd class="readout text-xl">{{ overview.counts.today }}</dd></div>
            <div class="rounded-xl bg-panel p-3"><dt class="text-xs text-ink/65">Queued</dt><dd class="readout text-xl">{{ overview.counts.queued }}</dd></div>
            <div class="rounded-xl bg-panel p-3"><dt class="text-xs text-ink/65">Completed</dt><dd class="readout text-xl">{{ overview.counts.completed }}</dd></div>
            <div class="rounded-xl bg-panel p-3"><dt class="text-xs text-ink/65">Failed</dt><dd class="readout text-xl">{{ overview.counts.failed }}</dd></div>
          </dl>
          <p class="ledger-label mt-5 mb-2">Member of</p>
          <div class="flex flex-wrap gap-1.5">
            <RouterLink v-for="p in overview.agent.projects" :key="p.id" :to="`/app/projects/${p.id}/work`" class="rounded-full border border-ink/15 px-2.5 py-0.5 text-xs hover:border-river/50">{{ p.name }}</RouterLink>
            <span v-if="!overview.agent.projects.length" class="text-xs text-ink/65">No projects yet: set one up under Projects.</span>
          </div>
        </section>

        <section class="panel p-5" aria-labelledby="ai-sub">
          <div class="flex items-center justify-between gap-2">
            <h2 id="ai-sub" class="text-lg font-semibold">Subscription on the server</h2>
            <StatusPill :status="overview.cli.uses_subscription ? 'active' : 'rejected'" :label="overview.cli.uses_subscription ? 'Connected' : 'Not connected'" />
          </div>
          <dl class="mt-3 grid grid-cols-[8rem_minmax(0,1fr)] gap-y-1.5 text-sm">
            <dt class="text-ink/65">Plan</dt><dd class="capitalize">{{ overview.cli.subscription || "—" }}</dd>
            <dt class="text-ink/65">Claude Code</dt><dd>{{ overview.cli.version || "not installed" }}</dd>
            <template v-if="overview.cli.email !== undefined">
              <dt class="text-ink/65">Signed in as</dt><dd class="truncate">{{ overview.cli.email || "—" }}</dd>
              <dt class="text-ink/65">Sign-in method</dt><dd>{{ overview.cli.auth_method === "claude.ai" ? "Claude subscription (no API key)" : overview.cli.auth_method || "—" }}</dd>
              <dt class="text-ink/65">Login renews by</dt><dd>{{ overview.cli.login_expires_at ? new Date(overview.cli.login_expires_at).toLocaleString() : "—" }}</dd>
            </template>
            <dt class="text-ink/65">Models</dt><dd>Chat {{ overview.models.chat }} · Agent {{ overview.models.agent || "plan default" }}</dd>
          </dl>
          <p v-if="overview.cli.error" class="mt-2 text-sm text-rust">{{ overview.cli.error }}</p>
          <p v-if="!overview.cli.uses_subscription && manage" class="mt-2 text-xs text-ink/70">
            On the server, as the user the services run as, run <code class="rounded bg-ink/[0.06] px-1">claude auth login</code> and sign in with the company's Claude account.
          </p>
          <p class="ledger-label mt-5 mb-2">Usage limits</p>
          <div v-if="windows.length" class="grid gap-3">
            <div v-for="w in windows" :key="w.id">
              <div class="flex justify-between text-xs"><span>{{ w.label }}</span><span class="readout">{{ w.pct }}% used</span></div>
              <div class="mt-1 h-2 overflow-hidden rounded-full bg-ink/10" role="progressbar" :aria-valuenow="w.pct" aria-valuemin="0" aria-valuemax="100" :aria-label="w.label">
                <div class="h-full rounded-full" :class="w.pct >= 90 ? 'bg-rust' : w.pct >= 70 ? 'bg-contour' : 'bg-moss'" :style="{ width: `${Math.min(100, w.pct)}%` }" />
              </div>
              <p v-if="w.resets" class="mt-0.5 text-xs text-ink/65">Resets {{ w.resets.toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" }) }}</p>
            </div>
            <p class="text-xs text-ink/65">As reported by the last session {{ since(overview.usage_at) }}.</p>
          </div>
          <p v-else class="text-sm text-ink/65">Shown after the first chat or session.</p>
        </section>
      </div>

      <section class="panel" aria-labelledby="ai-active">
        <div class="panel-head flex items-center justify-between">
          <h2 id="ai-active" class="font-medium">Active sessions</h2>
          <RouterLink to="/app/ai?tab=sessions" class="text-xs text-river hover:underline">All sessions</RouterLink>
        </div>
        <ul v-if="active.length" class="divide-y divide-ink/10">
          <li v-for="r in active" :key="r.id">
            <RouterLink :to="`/app/ai/sessions/${r.id}`" class="flex items-center gap-3 px-5 py-3 hover:bg-panel">
              <StatusPill :status="STATUS_TONE[r.status]" :label="STATUS_LABEL[r.status]" />
              <span class="min-w-0 flex-1 truncate text-sm"><span v-if="r.task_key" class="font-medium">{{ r.task_key }} · </span>{{ r.title }}</span>
              <span class="hidden text-xs text-ink/65 sm:block">{{ r.project_name }} · {{ duration(r.started_at, null) }}</span>
            </RouterLink>
          </li>
        </ul>
        <p v-else class="px-5 py-6 text-sm text-ink/65">Nothing running. Assign an issue to Claude on an AI-enabled project's board to start one.</p>
      </section>
    </div>

    <!-- ───────── sessions ───────── -->
    <div v-else-if="tab === 'sessions'" id="ai-panel-sessions" role="tabpanel" aria-labelledby="ai-tab-sessions" class="grid grid-cols-1 gap-4">
      <div class="flex flex-wrap items-end gap-3">
        <div class="field">
          <label for="ai-f-status" class="ledger-label">Status</label>
          <select id="ai-f-status" v-model="filter.status" class="input">
            <option value="">All</option>
            <option v-for="(label, s) in STATUS_LABEL" :key="s" :value="s">{{ label }}</option>
          </select>
        </div>
        <div class="field">
          <label for="ai-f-project" class="ledger-label">Project</label>
          <select id="ai-f-project" v-model="filter.project" class="input">
            <option value="">All</option>
            <option v-for="p in projects ?? []" :key="p.project" :value="String(p.project)">{{ p.project_name }}</option>
          </select>
        </div>
      </div>
      <div class="panel relative overflow-x-auto">
        <table class="ledger-table w-full text-sm">
          <thead><tr><th>Session</th><th>Project</th><th>Status</th><th>Started by</th><th>When</th><th>Took</th></tr></thead>
          <tbody>
            <tr v-for="r in runs ?? []" :key="r.id" class="cursor-pointer" @click="router.push(`/app/ai/sessions/${r.id}`)">
              <td class="max-w-[22rem]">
                <RouterLink :to="`/app/ai/sessions/${r.id}`" class="block truncate hover:underline" @click.stop>
                  <span v-if="r.task_key" class="font-medium">{{ r.task_key }} · </span>{{ r.title }}
                </RouterLink>
              </td>
              <td>{{ r.project_name }}</td>
              <td><StatusPill :status="STATUS_TONE[r.status]" :label="STATUS_LABEL[r.status]" /></td>
              <td>{{ r.triggered_by_name || "—" }}</td>
              <td class="whitespace-nowrap">{{ since(r.created_at) }}</td>
              <td class="whitespace-nowrap">{{ duration(r.started_at, r.ended_at) }}</td>
            </tr>
          </tbody>
        </table>
        <EmptyState v-if="runs && !runs.length" title="No sessions" hint="Sessions appear here once Claude starts working." />
      </div>
    </div>

    <!-- ───────── projects ───────── -->
    <div v-else-if="tab === 'projects'" id="ai-panel-projects" role="tabpanel" aria-labelledby="ai-tab-projects" class="grid grid-cols-1 gap-4">
      <p class="text-sm text-ink/70">
        On an enabled project Claude is a member: assign an issue to it on the board (or use <em>Assign to Claude</em> in the issue)
        and it works in the project's checkout on this server, comments, asks when unsure and moves the issue when done.
      </p>
      <div class="panel relative overflow-x-auto">
        <table class="ledger-table w-full text-sm">
          <thead><tr><th>Project</th><th>Claude</th><th>Server path</th><th>Finishes in</th><th>Active</th><th><span class="sr-only">Actions</span></th></tr></thead>
          <tbody>
            <tr v-for="p in projects ?? []" :key="p.project">
              <td><RouterLink :to="`/app/projects/${p.project}/work`" class="font-medium hover:underline">{{ p.project_name }}</RouterLink> <span class="text-xs text-ink/65">{{ p.project_key }}</span></td>
              <td><StatusPill :status="p.enabled ? 'active' : 'draft'" :label="p.enabled ? (p.auto_start ? 'On · auto-start' : 'On') : 'Off'" /></td>
              <td class="max-w-[16rem] truncate font-mono text-xs">{{ p.repo_path || "—" }}</td>
              <td>{{ p.finish_status === "done" ? "Done" : "In review" }}</td>
              <td>{{ p.active_runs }}</td>
              <td class="text-right whitespace-nowrap">
                <button v-if="p.enabled" type="button" class="btn-ghost btn-sm" @click="newRun.project = p.project">New session</button>
                <button v-if="p.can_edit" type="button" class="btn-ghost btn-sm ml-1" @click="edit(p)">Set up</button>
                <RouterLink v-if="p.can_admin && p.repo_path" :to="`/app/ai/server/${p.project}`" class="btn-ghost btn-sm ml-1">Server</RouterLink>
              </td>
            </tr>
          </tbody>
        </table>
        <EmptyState v-if="projects && !projects.length" title="No projects" hint="You can use Claude on projects you lead, or on any project you can open once you have the AI permission." />
      </div>

      <section v-if="newRun.project" class="panel p-5" aria-labelledby="ai-new">
        <h2 id="ai-new" class="font-medium">New session on {{ projects?.find((p) => p.project === newRun.project)?.project_name }}</h2>
        <p class="text-xs text-ink/65">A free-form task in the project's checkout, without a ticket.</p>
        <label for="ai-new-prompt" class="sr-only">What should Claude do?</label>
        <textarea id="ai-new-prompt" v-model="newRun.prompt" rows="4" class="input mt-3 w-full" placeholder="What should Claude do?" />
        <div class="mt-3 flex gap-2">
          <button type="button" class="btn-ink btn-sm" :disabled="newRun.busy || !newRun.prompt.trim()" @click="startFree">Start session</button>
          <button type="button" class="btn-ghost btn-sm" @click="newRun.project = 0">Cancel</button>
        </div>
      </section>

      <section v-if="editing" class="panel p-5" aria-labelledby="ai-edit">
        <h2 id="ai-edit" class="text-lg font-semibold">Claude on {{ editing.project_name }}</h2>
        <div class="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
          <label class="flex items-start gap-3 text-sm md:col-span-2">
            <input v-model="editing.enabled" type="checkbox" class="mt-1 accent-flag" />
            <span>Enable Claude on this project<span class="block text-xs text-ink/65">Adds Claude as a project member so issues can be assigned to it.</span></span>
          </label>
          <div class="field md:col-span-2">
            <label for="ai-path" class="ledger-label">Project path on the server</label>
            <input id="ai-path" v-model="editing.repo_path" class="input font-mono" :disabled="!editing.can_admin" placeholder="/root/webapps/splitup" />
            <p class="text-xs text-ink/65">{{ editing.can_admin ? "The git checkout Claude works in. Super admin only." : "Set by a super admin." }}</p>
          </div>
          <div class="field">
            <label for="ai-model" class="ledger-label">Model</label>
            <select id="ai-model" v-model="editing.model" class="input">
              <option v-for="m in MODELS" :key="m.id" :value="m.id">{{ m.label }}</option>
            </select>
          </div>
          <div class="field">
            <label for="ai-finish" class="ledger-label">When Claude finishes, move the issue to</label>
            <select id="ai-finish" v-model="editing.finish_status" class="input">
              <option value="done">Done</option>
              <option value="review">In review (a person checks it)</option>
            </select>
          </div>
          <label class="flex items-start gap-3 text-sm md:col-span-2">
            <input v-model="editing.auto_start" type="checkbox" class="mt-1 accent-flag" />
            <span>Start automatically when an issue is assigned to Claude</span>
          </label>
          <div class="field md:col-span-2">
            <label for="ai-instr" class="ledger-label">Standing instructions</label>
            <textarea id="ai-instr" v-model="editing.instructions" rows="5" class="input" placeholder="e.g. Use pnpm. Run `pnpm test` before finishing. Open a PR to develop with gh." />
          </div>
          <div class="field">
            <label for="ai-mode" class="ledger-label">Permissions</label>
            <select id="ai-mode" v-model="editing.permission_mode" class="input" :disabled="!editing.can_admin">
              <option value="acceptEdits">Edit files; run only allowed commands</option>
              <option value="auto">Auto (safety classifier approves each action)</option>
            </select>
          </div>
          <div class="field">
            <label for="ai-tools" class="ledger-label">Extra allowed commands</label>
            <textarea id="ai-tools" v-model="editing.allowed_tools" rows="3" class="input font-mono text-xs" :disabled="!editing.can_admin" placeholder="Bash(pnpm *)&#10;Bash(gh pr create*)" />
            <p class="text-xs text-ink/65">One Claude Code rule per line. Git, file edits, tests and builds are allowed by default.</p>
          </div>
        </div>
        <div class="mt-5 flex gap-2">
          <button type="button" class="btn-ink btn-sm" :disabled="saving" @click="saveProject">{{ saving ? "Saving…" : "Save" }}</button>
          <button type="button" class="btn-ghost btn-sm" @click="editing = null">Cancel</button>
        </div>
      </section>
    </div>

    <!-- ───────── access ───────── -->
    <div v-else-if="tab === 'access'" id="ai-panel-access" role="tabpanel" aria-labelledby="ai-tab-access" class="grid grid-cols-1 gap-4">
      <p class="text-sm text-ink/70">
        <strong class="font-medium text-ink">Assistant</strong>: the chat bubble; it reads only what that person can already see.
        <strong class="font-medium text-ink">Sessions</strong>: start, watch and talk to Claude on any project they can open (project leads can always do this on their own projects).
      </p>
      <label for="ai-access-q" class="sr-only">Find a person</label>
      <input id="ai-access-q" v-model="accessQuery" class="input max-w-xs" placeholder="Find a person…" />
      <div class="panel relative overflow-x-auto">
        <table class="ledger-table w-full text-sm">
          <thead><tr><th>Person</th><th>Role</th><th>Assistant</th><th>Sessions</th></tr></thead>
          <tbody>
            <tr v-for="r in shownAccess" :key="r.id">
              <td>{{ r.name }} <span class="block text-xs text-ink/65">{{ r.email }}</span></td>
              <td>{{ ROLE_LABEL[r.role as Role] ?? r.role }}</td>
              <td><input type="checkbox" class="accent-flag" :checked="r.chat" :disabled="r.always" :aria-label="`Assistant for ${r.name}`" @change="setAccess(r, 'chat', ($event.target as HTMLInputElement).checked)" /></td>
              <td><input type="checkbox" class="accent-flag" :checked="r.agent" :disabled="r.always" :aria-label="`Sessions for ${r.name}`" @change="setAccess(r, 'agent', ($event.target as HTMLInputElement).checked)" /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ───────── settings ───────── -->
    <div v-else-if="tab === 'settings' && settings" id="ai-panel-settings" role="tabpanel" aria-labelledby="ai-tab-settings" class="panel grid grid-cols-1 max-w-xl gap-4 p-5">
      <div class="field">
        <label for="ai-chat-model" class="ledger-label">Assistant model</label>
        <select id="ai-chat-model" v-model="settings.chat_model" class="input">
          <option v-for="m in MODELS.slice(1)" :key="m.id" :value="m.id">{{ m.label }}</option>
        </select>
      </div>
      <div class="field">
        <label for="ai-agent-model" class="ledger-label">Default session model</label>
        <select id="ai-agent-model" v-model="settings.agent_model" class="input">
          <option v-for="m in MODELS" :key="m.id" :value="m.id">{{ m.label }}</option>
        </select>
      </div>
      <div class="field">
        <label for="ai-parallel" class="ledger-label">Sessions at once</label>
        <input id="ai-parallel" v-model.number="settings.max_parallel_runs" type="number" min="1" max="10" class="input w-24" />
        <p class="text-xs text-ink/65">More run in parallel; the rest queue. Every session draws on the same subscription limits.</p>
      </div>
      <div class="field">
        <label for="ai-clear" class="ledger-label">Claude's access level</label>
        <select id="ai-clear" v-model.number="settings.agent_clearance" class="input">
          <option v-for="(label, level) in LEVEL_LABEL" :key="level" :value="Number(level)">{{ label }}</option>
        </select>
        <p class="text-xs text-ink/65">The Claude account's clearance on its projects, as for any member.</p>
      </div>
      <div class="flex gap-2">
        <button type="button" class="btn-ink btn-sm" @click="saveSettings()">Save</button>
        <button type="button" class="btn-ghost btn-sm" @click="saveSettings(true)">Recheck subscription</button>
      </div>
    </div>
  </div>
</template>
