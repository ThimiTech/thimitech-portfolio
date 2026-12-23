<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import PageHeader from "@/components/app/ui/PageHeader.vue";
import TabBar from "@/components/app/ui/TabBar.vue";
import { useTabQuery } from "@/components/app/ui/crumb";
import { errorText } from "@/components/app/ai/ai";
import { useAuth } from "@/stores/auth";
import OverviewTab from "@/components/app/server/OverviewTab.vue";
import ServicesTab from "@/components/app/server/ServicesTab.vue";
import SitesTab from "@/components/app/server/SitesTab.vue";
import ClaudeTab from "@/components/app/server/ClaudeTab.vue";
import StorageTab from "@/components/app/server/StorageTab.vue";
import AccessTab from "@/components/app/server/AccessTab.vue";
import TrafficTab from "@/components/app/server/TrafficTab.vue";
import ErrorsTab from "@/components/app/server/ErrorsTab.vue";
import { ago, serverApi, TONE_CLASS, TONE_DOT, type DomainRow, type Live, type Point, type Tone } from "@/components/app/server/server";

/** Server health: what runs on this box, how hard it works, which sites answer, and what Claude costs it.
 *  Polls only while the tab is visible and a live view is open, so an idle page costs nothing. */
const { user } = useAuth();
const live = ref<Live | null>(null);
const points = ref<Point[]>([]);
const hours = ref(24);
const domains = ref<DomainRow[]>([]);
const domainsAt = ref<string | null>(null);
const error = ref("");
const loading = ref(false);
const paused = ref(false);
const now = ref(Date.now());
let liveTimer: number | undefined;
let slowTimer: number | undefined;
let clock: number | undefined;

const failed = computed(() => live.value?.services.filter((u) => u.state === "failed") ?? []);
const down = computed(() => domains.value.filter((d) => d.up === false));
const sessions = computed(() => live.value?.ai.sessions.length ?? 0);
const tabs = computed(() => [
  { id: "overview", label: "Overview" },
  { id: "services", label: "Services", count: failed.value.length },
  { id: "sites", label: "Sites", count: down.value.length },
  { id: "traffic", label: "Traffic" },
  { id: "errors", label: "Errors" },
  { id: "claude", label: "Claude", count: sessions.value },
  { id: "storage", label: "Storage" },
  { id: "access", label: "Access" },
]);
const tab = useTabQuery(() => tabs.value.map((t) => t.id), "overview");
const LIVE_TABS = ["overview", "services", "claude"];

async function loadLive() {
  window.clearTimeout(liveTimer);
  if (document.visibilityState === "visible" && !paused.value) {
    loading.value = true;
    try {
      live.value = await serverApi.live();
      error.value = "";
    } catch (e) {
      error.value = errorText(e, "Couldn't read the server.");
    } finally {
      loading.value = false;
    }
  }
  liveTimer = window.setTimeout(loadLive, LIVE_TABS.includes(tab.value) ? 10000 : 60000);
}

async function loadSlow() {
  window.clearTimeout(slowTimer);
  try {
    const [h, d] = await Promise.all([serverApi.history(hours.value), serverApi.domains()]);
    points.value = h.points;
    domains.value = d.domains;
    domainsAt.value = d.checked_at;
  } catch {
    /* the live view still works; history fills in on the next round */
  }
  slowTimer = window.setTimeout(loadSlow, 5 * 60000);
}

function onVisible() {
  if (document.visibilityState === "visible") loadLive();
}

watch(hours, loadSlow);
watch(tab, (t) => LIVE_TABS.includes(t) && loadLive());
onMounted(() => {
  loadLive();
  loadSlow();
  document.addEventListener("visibilitychange", onVisible);
  clock = window.setInterval(() => (now.value = Date.now()), 5000);
});
onBeforeUnmount(() => {
  window.clearTimeout(liveTimer);
  window.clearTimeout(slowTimer);
  window.clearInterval(clock);
  document.removeEventListener("visibilitychange", onVisible);
});

/** The one-line verdict, then each problem with where to look. */
const problems = computed(() => {
  const l = live.value;
  if (!l?.available) return [];
  const out: { tone: Tone; text: string; tab: string }[] = [];
  for (const u of failed.value) out.push({ tone: "bad", text: `${u.unit} has failed`, tab: "services" });
  for (const d of down.value) out.push({ tone: "bad", text: `${d.host} is not answering${d.error ? ` (${d.error})` : d.status ? ` (HTTP ${d.status})` : ""}`, tab: "sites" });
  const m = l.host.memory;
  if (m.available / m.total < 0.1) out.push({ tone: "bad", text: `Only ${Math.round((m.available / m.total) * 100)}% of memory is free`, tab: "overview" });
  const stall = l.host.pressure.memory.some?.avg60 ?? 0;
  if (stall >= 5) out.push({ tone: stall >= 20 ? "bad" : "warn", text: `Tasks waited on memory ${stall.toFixed(0)}% of the last minute (the server feels slow)`, tab: "overview" });
  for (const d of l.host.disks) if (d.used / d.total >= 0.85) out.push({ tone: d.used / d.total >= 0.92 ? "bad" : "warn", text: `Disk ${d.mount} is ${Math.round((d.used / d.total) * 100)}% full`, tab: "storage" });
  for (const d of domains.value) if (d.up && d.cert_days != null && d.cert_days < 14) out.push({ tone: "warn", text: `${d.host}: certificate expires in ${d.cert_days} days`, tab: "sites" });
  if (!l.ai.memory_ok && l.ai.queued) out.push({ tone: "warn", text: `${l.ai.queued} Claude session(s) waiting for free memory`, tab: "claude" });
  if (!l.ai.isolated && l.systemd) out.push({ tone: "warn", text: "Claude sessions are not isolated: they share the website's memory and stop when it restarts", tab: "claude" });
  return out;
});
const verdict = computed<{ tone: Tone; text: string }>(() => {
  if (!live.value) return { tone: "idle", text: "Reading the server…" };
  if (!live.value.available) return { tone: "idle", text: "This machine has no /proc: run the workspace on the Linux server to see its health." };
  const bad = problems.value.filter((p) => p.tone === "bad").length;
  if (bad) return { tone: "bad", text: `${bad} problem${bad === 1 ? "" : "s"} need${bad === 1 ? "s" : ""} attention` };
  if (problems.value.length) return { tone: "warn", text: "Running, with things to watch" };
  const running = live.value.services.filter((u) => u.state === "active").length;
  return { tone: "good", text: `All good: ${running} services running, ${domains.value.filter((d) => d.up).length} sites answering` };
});
const updated = computed(() => {
  void now.value;
  return live.value?.at ? ago(live.value.at) : "";
});
</script>

<template>
  <div>
    <PageHeader title="Server health." description="Services, sites, traffic and errors, memory, disk and Claude's footprint on this server. Live while you look; a small sample every 5 minutes otherwise.">
      <template #actions>
        <span v-if="updated" class="text-xs text-ink/65" aria-live="off">Updated {{ updated }}</span>
        <button type="button" class="btn-ghost btn-sm" :aria-pressed="paused" @click="paused = !paused; !paused && loadLive()">
          {{ paused ? "Resume live" : "Pause" }}
        </button>
        <button type="button" class="btn-ink btn-sm" :disabled="loading" @click="loadLive(); loadSlow()">{{ loading ? "Reading…" : "Refresh" }}</button>
      </template>
    </PageHeader>

    <p v-if="error && !live" class="mb-4 rounded-xl border border-rust/30 bg-rust/5 px-4 py-3 text-sm text-rust" role="alert">{{ error }}</p>

    <section class="panel mb-6 overflow-hidden" aria-label="Summary">
      <div class="flex items-center gap-3 px-5 py-3.5">
        <span class="relative flex h-2.5 w-2.5 shrink-0" aria-hidden="true">
          <span v-if="verdict.tone === 'bad'" class="absolute inset-0 animate-ping rounded-full bg-rust/60" />
          <span class="relative h-2.5 w-2.5 rounded-full" :class="TONE_DOT[verdict.tone]" />
        </span>
        <p class="min-w-0 flex-1 text-sm font-medium text-ink" role="status">{{ verdict.text }}</p>
        <span v-if="error && live" class="text-xs text-rust">Last refresh failed</span>
      </div>
      <ul v-if="problems.length" class="divide-y divide-ink/10 border-t border-ink/15">
        <li v-for="p in problems" :key="p.text">
          <button type="button" class="flex w-full items-center gap-3 px-5 py-2 text-left text-sm hover:bg-panel/50" @click="tab = p.tab">
            <span class="shrink-0 rounded-full border px-2 text-xs leading-5 font-medium" :class="TONE_CLASS[p.tone]">{{ p.tone === "bad" ? "Act" : "Watch" }}</span>
            <span class="min-w-0 flex-1 break-words text-ink/80">{{ p.text }}</span>
            <svg viewBox="0 0 24 24" class="h-4 w-4 shrink-0 text-ink/65" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
          </button>
        </li>
      </ul>
    </section>

    <TabBar v-model="tab" :tabs="tabs" label="Server health" id-prefix="srv" class="mb-6" />

    <div :id="`srv-panel-${tab}`" role="tabpanel" :aria-labelledby="`srv-tab-${tab}`">
      <template v-if="live?.available || ['sites', 'traffic', 'errors', 'access', 'storage'].includes(tab)">
        <OverviewTab v-if="tab === 'overview' && live" :live="live" :points="points" v-model:hours="hours" @changed="loadLive" />
        <ServicesTab v-else-if="tab === 'services' && live" :live="live" @changed="loadLive" />
        <SitesTab v-else-if="tab === 'sites'" :domains="domains" :checked-at="domainsAt" @update="(d, at) => { domains = d; domainsAt = at; }" />
        <TrafficTab v-else-if="tab === 'traffic'" />
        <ErrorsTab v-else-if="tab === 'errors'" />
        <ClaudeTab v-else-if="tab === 'claude' && live" :live="live" :points="points" @changed="loadLive" />
        <StorageTab v-else-if="tab === 'storage'" />
        <AccessTab v-else-if="tab === 'access'" :me="user?.id ?? 0" />
      </template>
      <p v-else-if="!live" class="py-16 text-center text-sm text-ink/65" role="status">Reading the server…</p>
    </div>
  </div>
</template>
