<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import api from "@/api/api";
import { useAuth } from "@/stores/auth";
import StatusPill from "../../components/app/ui/StatusPill.vue";
import Avatar from "../../components/app/ui/Avatar.vue";
import PunchCard from "../../components/app/attendance/PunchCard.vue";
import CountdownPanel from "../../components/app/attendance/CountdownPanel.vue";
import { errMsg, fmtDay, STATUS_META, type Countdown, type TodayResponse } from "../../components/app/attendance/attendance";
import { fmtDays, type Balance, type LeaveRequest } from "../../components/app/leave/leave";
import { CATEGORY_LABEL, fmtRel, type Notice } from "../../components/app/notices/notices";
import { KIND, itemKey, npDate, npTime, type FeedItem } from "../../components/app/calendar/calendar";
import { dateLabel, HEALTH, isOverdue, type Task } from "../../components/app/pm/pm";
import TodoWidget, { type Todo } from "../../components/app/todos/TodoWidget.vue";
import ManageWidget from "../../components/app/org/ManageWidget.vue";
import SkeletonBlock from "../../components/app/ui/SkeletonBlock.vue";
import WorldClocks from "../../components/app/ui/WorldClocks.vue";
import { savePreferences } from "../../components/app/ui/preferences";
import { toast } from "../../components/app/ui/toast";

import type {Direction} from "@/components/app/org/org";
interface PinnedProject {
  id: number; name: string; key: string; health: keyof typeof HEALTH; archived: boolean; due_date: string | null; lead: string;
  progress: { total: number; done: number; percent: number }; my_open: number; sprint: { name: string; end_date: string } | null;
}
type PulseKey = "present" | "late" | "absent" | "on_leave" | "not_checked_in";
type Counts = Record<PulseKey, number> & { total: number };

interface Dashboard {
  direction?: Partial<Direction>;
  today: TodayResponse;
  countdown?: Countdown;
  leave: { year: number; balances: Balance[]; my_pending: number };
  approvals: { count: number; items: LeaveRequest[] };
  notices: { unread: number; items: Notice[] };
  my_tasks: { open: number; overdue: number; items: Task[] };
  pinned_projects: PinnedProject[];
  todos: Todo[];
  upcoming: { days: number; items: FeedItem[] };
  celebrations: FeedItem[];
  team: { day_kind: string; counts: Counts; pending_leave: number } | null;
  /** manager: their team; hr_admin+: everyone; null for employees */
  on_leave_today: { id: number; full_name: string; photo: string | null }[] | null;
  org: {
    day_kind: string;
    attendance: Counts;
    pending_leave: number;
    headcount: { id: number; name: string; count: number }[];
    unassigned: number;
    total_staff: number;
  } | null;
}

const { user, hasRole } = useAuth();
const data = ref<Dashboard | null>(null);
const direction = computed(() => data.value?.direction ?? {});
const loading = ref(true);
const error = ref("");

type CountKey =
  | "leave_approvals" | "attendance_corrections" | "overdue_tasks" | "new_applications"
  | "due_inquiries" | "new_inquiries" | "finance_review" | "bills_to_review" | "resource_requests" | "onboarding_open" | "unread_notices" | "server_alerts";
const counts = ref<Partial<Record<CountKey, number>>>({});

// Only things that need the reader to act, most urgent first. Zero counts are left out.
const ATTENTION: { key: CountKey; one: string; many: string; to: string }[] = [
  { key: "server_alerts", one: "server problem", many: "server problems", to: "/app/server" },
  { key: "leave_approvals", one: "leave request to decide", many: "leave requests to decide", to: "/app/leave?tab=approvals" },
  { key: "attendance_corrections", one: "attendance correction to decide", many: "attendance corrections to decide", to: "/app/attendance?tab=corrections" },
  { key: "overdue_tasks", one: "overdue task", many: "overdue tasks", to: "/app/projects" },
  { key: "new_applications", one: "new job application", many: "new job applications", to: "/app/hiring" },
  { key: "due_inquiries", one:"client follow-up due", many:"client follow-ups due",to:"/app/inquiries?due=1" },
  { key: "new_inquiries", one: "new inquiry", many: "new inquiries", to: "/app/inquiries" },
  { key: "finance_review", one: "finance item to review", many: "finance items to review", to: "/app/finance" },
  { key: "bills_to_review", one: "staff VAT bill to review", many: "staff VAT bills to review", to: "/app/finance?tab=bills&status=submitted" },
  { key: "resource_requests", one: "resource request waiting", many: "resource requests waiting", to: "/app/inventory?tab=Requests" },
  { key: "onboarding_open", one: "onboarding step left", many: "onboarding steps left", to: "/app/profile" },
  { key: "unread_notices", one: "unread notice", many: "unread notices", to: "/app/notices" },
];
const attention = computed(() =>
  ATTENTION.map((a) => ({ ...a, n: counts.value[a.key] ?? 0 })).filter((a) => a.n > 0),
);

async function load() {
  error.value = "";
  api.get("nav-counts/").then((r) => (counts.value = r.data)).catch(() => {});
  try {
    data.value = (await api.get<Dashboard>("dashboard/")).data;
  } catch (e) {
    error.value = errMsg(e, "Couldn't load your dashboard.");
  } finally {
    loading.value = false;
  }
}
const TASK_STATUS: Record<string, { pill: string; label: string }> = {
  backlog: { pill: "neutral", label: "Backlog" },
  active: { pill: "in_progress", label: "In progress" },
  review: { pill: "review", label: "In review" },
};

onMounted(load);

// ── Greeting (Nepal time) ───────────────────────────────
const TZ = "Asia/Kathmandu";
const hour = Number(new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", hourCycle: "h23" }).format(new Date()));
const salutation = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
const firstName = computed(() => user.value?.first_name || user.value?.full_name || "there");
const dateLine = computed(() =>
  new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date()),
);
const dayNote = computed(() => {
  const t = data.value?.today;
  if (!t || t.is_working_day) return "";
  return t.day_kind === "holiday" ? t.holiday_name ?? "Public holiday" : "Weekend";
});

// ── Leave balances ──────────────────────────────────────
function balanceBar(b: Balance) {
  const max = Math.max(b.quota, b.used + b.pending, 1);
  return { used: (100 * b.used) / max, pending: (100 * b.pending) / max };
}

// ── Upcoming route: one station per day, items placed on max(start, today) ──
const stations = computed(() => {
  const d = data.value;
  if (!d) return [];
  const today = d.today.date;
  const map = new Map<string, FeedItem[]>();
  for (const i of d.upcoming.items) {
    const day = npDate(i.start) < today ? today : npDate(i.start);
    map.set(day, [...(map.get(day) ?? []), i]);
  }
  return [...map.entries()].slice(0, 8).map(([day, items]) => ({ day, offset: daysBetween(today, day), items }));
});
function daysBetween(a: string, b: string) {
  const t = (s: string) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
  return Math.round((t(b) - t(a)) / 86400000);
}
const stationLabel = (offset: number) => (offset === 0 ? "Today" : offset === 1 ? "Tomorrow" : `In ${offset} days`);
function itemDetail(i: FeedItem) {
  if (i.kind === "event") return i.all_day ? "All day" : `${npTime(i.start)}–${npTime(i.end)}${i.meta.location ? `, ${i.meta.location}` : ""}`;
  if (i.kind === "holiday") return i.meta.is_optional ? "Optional holiday" : "Public holiday";
  if (i.kind === "leave") return i.start === i.end ? (i.meta.half_day ? "Half day" : "1 day") : `Until ${fmtDay(i.end)}`;
  return KIND[i.kind].label;
}

// ── Pulse tiles (team = manager+, org = hr_admin+) ──────
const PULSE: PulseKey[] = ["present", "late", "absent", "on_leave", "not_checked_in"];
const FILL: Record<PulseKey, string> = {
  present: "fill-moss", late: "fill-contour", absent: "fill-rust", on_leave: "fill-sky", not_checked_in: "fill-ink/15",
};
function segments(c: Counts) {
  const total = PULSE.reduce((s, k) => s + c[k], 0);
  let x = 0;
  return PULSE.filter((k) => c[k]).map((k) => {
    const w = (100 * c[k]) / total;
    const seg = { key: k, x, w };
    x += w;
    return seg;
  });
}
const describe = (c: Counts) => PULSE.map((k) => `${STATUS_META[k].label} ${c[k]}`).join(", ");

// One pulse: the whole organization for HR, otherwise the departments this manager runs.
const pulse = computed(() => {
  const d = data.value;
  if (d?.org) return { caption: "Everyone on staff", counts: d.org.attendance, dayKind: d.org.day_kind };
  if (d?.team) return { caption: "Departments you manage", counts: d.team.counts, dayKind: d.team.day_kind };
  return null;
});


// ── Layout: which panels, in what order and width. Saved to my account (preferences.dashboard). ──
type Size = 1 | 2 | 3;
interface Widget { id: string; title: string; size: Size; available?: () => boolean }
const WIDGETS: Widget[] = [
  { id: "overview", title: "Quick links", size: 3 },
  { id: "punch", title: "Check in / out", size: 3 },
  { id: "attention", title: "Waiting on you", size: 2 },
  { id: "direction", title: "Company direction", size: 1 },
  { id: "countdown", title: "Countdown", size: 1, available: () => !!data.value?.countdown },
  { id: "pulse", title: "Who is in today", size: 1, available: () => !!pulse.value },
  { id: "tasks", title: "My tasks", size: 2 },
  { id: "todos", title: "My to-dos", size: 1 },
  { id: "road", title: "Coming up", size: 1 },
  { id: "notices", title: "Notice board", size: 1 },
  { id: "pinned", title: "Pinned projects", size: 1 },
  { id: "leave", title: "Leave balance", size: 1 },
  { id: "manage", title: "Manage company", size: 1, available: () => hasRole("hr_admin") },
  { id: "clocks", title: "World clocks", size: 1 },
];
// The default is the short version; the rest is one click away under Customise.
const DEFAULT_HIDDEN = ["leave", "manage", "clocks"];
const SPAN: Record<Size, string> = { 1: "", 2: "md:col-span-2", 3: "md:col-span-2 lg:col-span-3" };
const route = useRoute();
const router = useRouter();
// Until someone arranges their own layout, let narrow panels fill the gaps beside wide ones.
const arranged = computed(() => Object.keys(user.value?.preferences?.dashboard ?? {}).length > 0);
const editing = ref(route.query.customise === "1");
watch(editing, (on) => { if (!on && route.query.customise) router.replace({ query: {} }); });

const saved = computed(() => user.value?.preferences?.dashboard ?? {});
const order = ref<string[]>([]);
const hidden = ref<string[]>([]);
const sizes = ref<Record<string, Size>>({});
watch(saved, (d) => {
  const known = WIDGETS.map((w) => w.id);
  const mine = (d.order ?? []).filter((id) => known.includes(id));
  order.value = [...mine, ...known.filter((id) => !mine.includes(id))];
  hidden.value = [...(d.hidden ?? []), ...DEFAULT_HIDDEN.filter((id) => !(d.order ?? []).includes(id) && !(d.hidden ?? []).includes(id))];
  sizes.value = { ...(d.size ?? {}) };
}, { immediate: true });

const usable = computed(() => order.value.map((id) => WIDGETS.find((w) => w.id === id)!).filter((w) => !w.available || w.available()));
const visibleWidgets = computed(() => usable.value.filter((w) => !hidden.value.includes(w.id)));
const hiddenWidgets = computed(() => usable.value.filter((w) => hidden.value.includes(w.id)));
const sizeOf = (id: string): Size => sizes.value[id] ?? WIDGETS.find((w) => w.id === id)!.size;

let saveTimer: ReturnType<typeof setTimeout> | undefined;
function persist() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    savePreferences({ dashboard: { order: order.value, hidden: hidden.value, size: sizes.value } })
      .catch(() => toast.error("Couldn't save your layout. It will reset when you reload."));
  }, 400);
}
function move(id: string, by: -1 | 1) {
  // step past panels that are hidden or not available to me, so one click always visibly moves it
  const seen = visibleWidgets.value.map((w) => w.id);
  const target = seen[seen.indexOf(id) + by];
  if (!target) return;
  reorder(id, target, by > 0);
  persist();
}
function reorder(id: string, target: string, after: boolean) {
  const list = order.value.filter((x) => x !== id);
  list.splice(list.indexOf(target) + (after ? 1 : 0), 0, id);
  order.value = list;
}
function resize(id: string, n: Size) {
  sizes.value = { ...sizes.value, [id]: n };
  persist();
}
function hide(id: string) {
  hidden.value = [...hidden.value, id];
  persist();
}
function show(id: string) {
  hidden.value = hidden.value.filter((x) => x !== id);
  persist();
}
async function resetLayout() {
  clearTimeout(saveTimer);
  await savePreferences({ dashboard: {} }).catch(() => toast.error("Couldn't reset your layout."));
}

const layouts = [
  {label:"My day", ids:["overview","punch","tasks","todos","road","leave","notices"]},
  {label:"Delivery", ids:["overview","tasks","pinned","attention","road","punch"]},
  {label:"Company", ids:["overview","attention","direction","pulse","manage","notices","punch"]},
];
function applyLayout(ids:string[]){
  const rest=WIDGETS.map(w=>w.id).filter(id=>!ids.includes(id));
  order.value=[...ids,...rest];
  hidden.value=rest;
  sizes.value={};
  persist();
}
const links=computed(()=>[
  {label:"Open tasks",value:data.value?.my_tasks.open,to:"/app/projects"},
  {label:"Unread notices",value:data.value?.notices.unread,to:"/app/notices"},
  hasRole("manager") ? {label:"New inquiries",value:counts.value.new_inquiries ?? "–",to:"/app/inquiries?status=new"} :
    {label:"Pending leave",value:data.value?.leave.my_pending,to:"/app/leave"},
  {label:"People",value:data.value?.org?.total_staff ?? "↗",to:"/app/people"},
  hasRole("hr_admin") ? {label:"Inventory requests",value:counts.value.resource_requests ?? "–",to:"/app/inventory?tab=Requests"} :
    {label:"My equipment",value:"↗",to:"/app/my-assets"},
]);
// drag and drop (mouse/touchpad); the arrow buttons do the same from the keyboard
const dragId = ref<string | null>(null);
let lastOver: string | null = null; // swap once per panel entered, or the two panels flip back and forth under the cursor
function onDragStart(e: DragEvent, id: string) {
  if (!editing.value) return;
  dragId.value = id;
  lastOver = id;
  e.dataTransfer?.setData("text/plain", id);
  if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
}
function onDragOver(target: string) {
  const id = dragId.value;
  if (!id || target === lastOver) return;
  lastOver = target;
  if (id === target) return;
  const ids = order.value;
  reorder(id, target, ids.indexOf(id) < ids.indexOf(target));
}
function onDrop() {
  if (!dragId.value) return;
  dragId.value = null;
  persist();
}
</script>

<template>
  <div>
    <header class="winter-dashboard mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div>
        <h1 class="text-2xl leading-tight font-bold tracking-tight sm:text-[28px]">{{ salutation }}, {{ firstName }}</h1>
        <p class="mt-1 text-sm text-ink/70">{{ dateLine }}<template v-if="dayNote">, {{ dayNote }}</template></p>
      </div>
      <div class="flex items-center gap-2">
        <template v-if="!editing">
          <RouterLink to="/app/leave?apply=1" class="btn-ghost">Apply for leave</RouterLink>
          <button type="button" class="btn-primary" @click="editing = true">Customise</button>
        </template>
        <template v-else>
          <button type="button" class="btn-ghost" @click="resetLayout">Reset</button>
          <button type="button" class="btn-primary" @click="editing = false">Done</button>
        </template>
      </div>
    </header>

    <div v-if="editing" class="panel mb-5 px-5 py-4" role="region" aria-label="Customise dashboard">
      <div class="mb-3 flex flex-wrap items-center gap-2 text-sm">Replace layout
        <button v-for="layout in layouts" :key="layout.label" class="btn-ghost btn-sm" @click="applyLayout(layout.ids)">{{layout.label}}</button>
      </div>
      <p class="text-sm">Drag a panel to move it, or use its arrows. Changes save as you go.</p>
      <div v-if="hiddenWidgets.length" class="mt-3 flex flex-wrap items-center gap-2">
        <span class="text-[13px] text-ink/70">Add a panel</span>
        <button v-for="w in hiddenWidgets" :key="w.id" type="button" class="btn-ghost btn-sm" @click="show(w.id)">
          <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>{{ w.title }}
        </button>
      </div>
    </div>

    <div v-if="loading" class="grid grid-cols-1 gap-5 lg:grid-cols-3" aria-busy="true" aria-label="Loading dashboard">
      <div class="panel h-[74px] lg:col-span-3" />
      <div class="panel p-5 lg:col-span-2"><SkeletonBlock :rows="4" /></div>
      <div class="panel p-5"><SkeletonBlock :rows="4" /></div>
    </div>

    <div v-else-if="error" class="panel flex flex-col items-start gap-3 p-5 sm:flex-row sm:items-center sm:justify-between" role="alert">
      <p class="text-sm">{{ error }}</p>
      <button type="button" class="btn-ghost btn-sm" @click="loading = true; load()">Try again</button>
    </div>

    <ol v-else-if="data" class="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3" :class="!arranged && !editing && 'grid-flow-dense'" aria-label="Dashboard panels">
      <li
        v-for="(w, i) in visibleWidgets"
        :key="w.id"
        class="min-w-0"
        :class="[SPAN[sizeOf(w.id)], dragId === w.id && 'opacity-50']"
        :draggable="editing"
        @dragstart="onDragStart($event, w.id)"
        @dragover.prevent="onDragOver(w.id)"
        @drop.prevent="onDrop"
        @dragend="onDrop"
      >
        <div v-if="editing" class="mb-2 flex cursor-grab flex-wrap items-center gap-1 rounded-lg bg-flag/10 px-2 py-1 text-[13px]">
          <span class="min-w-0 flex-1 truncate font-semibold">{{ w.title }}</span>
          <button type="button" class="tool" :disabled="i === 0" :aria-label="`Move ${w.title} earlier`" @click="move(w.id, -1)"><svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 6-6 6 6 6" /></svg></button>
          <button type="button" class="tool" :disabled="i === visibleWidgets.length - 1" :aria-label="`Move ${w.title} later`" @click="move(w.id, 1)"><svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg></button>
          <span class="flex" role="radiogroup" :aria-label="`${w.title} width`">
            <button v-for="n in ([1, 2, 3] as const)" :key="n" type="button" role="radio" :aria-checked="sizeOf(w.id) === n" class="tool" :class="sizeOf(w.id) === n && 'bg-sheet font-bold text-flag'" :title="['Narrow', 'Wide', 'Full width'][n - 1]" :aria-label="['Narrow', 'Wide', 'Full width'][n - 1]" @click="resize(w.id, n)">{{ ["S", "M", "L"][n - 1] }}</button>
          </span>
          <button type="button" class="tool" :aria-label="`Hide ${w.title}`" title="Hide" @click="hide(w.id)"><svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg></button>
        </div>
        <div :inert="editing || undefined" class="h-full" :class="editing && 'pointer-events-none select-none'">
          <nav v-if="w.id === 'overview'" aria-label="Quick links" class="panel grid h-full grid-cols-2 overflow-hidden" :class="sizeOf(w.id)===3?'sm:grid-cols-5':''">
            <RouterLink v-for="link in links" :key="link.to" :to="link.to" class="group flex flex-col justify-between border-l border-ink/10 px-4 py-3 transition-colors hover:bg-flag/10">
              <span class="text-sm text-ink/75">{{link.label}}</span>
              <span class="readout mt-1 flex items-center justify-between text-2xl font-semibold">{{link.value}}<span v-if="link.value!=='↗'" class="text-base text-flag transition-transform group-hover:translate-x-1">→</span></span>
            </RouterLink>
          </nav>
          <RouterLink v-else-if="w.id === 'direction'" to="/app/organization" class="relative block h-full overflow-hidden rounded-xl bg-[#123e43] p-5 text-white hover:bg-[#174c52]">
            <svg class="pointer-events-none absolute right-0 bottom-0 opacity-25" width="190" height="145" viewBox="0 0 190 145" fill="none" stroke="#9be3cb" aria-hidden="true">
              <path v-for="n in 16" :key="n" :transform="`translate(${n*6} ${n*4})`" d="M0 165Q9 86 49 90C131 100 59 7 196 3"/>
            </svg>
            <div class="relative">
              <h2 class="flex justify-between font-semibold">Company direction <span>↗</span></h2>
              <p class="mt-3 line-clamp-3 text-lg leading-snug">{{direction.goal || direction.vision || (hasRole('super_admin')?'Set our first goal':'Explore the organization')}}</p>
              <template v-if="direction.goal && direction.target">
                <progress class="mt-4 h-2 w-full accent-[#7bd9ba]" :value="direction.current" :max="direction.target" :aria-label="direction.goal"/>
                <p class="mt-1 text-sm">{{direction.current}} / {{direction.target}} · {{direction.owner}}</p>
              </template>
            </div>
          </RouterLink>
          <section v-else-if="w.id === 'attention'" class="panel h-full" aria-labelledby="attn-title">
            <div class="panel-head"><h2 id="attn-title" class="panel-title">Waiting on you</h2></div>
            <p v-if="!attention.length" class="panel-body text-sm text-ink/70">Nothing right now. You're all caught up.</p>
            <ul v-else class="grid pb-2" :class="sizeOf(w.id) > 1 && attention.length > 3 && 'sm:grid-cols-2'">
              <li v-for="a in attention" :key="a.key">
                <RouterLink :to="a.to" class="flex min-h-11 items-center gap-3 px-5 py-2 text-sm transition-colors hover:bg-panel/50 focus-visible:bg-panel/50 focus-visible:outline-none">
                  <span class="readout min-w-6 text-lg leading-none font-bold text-flag">{{ a.n }}</span>
                  <span class="min-w-0 flex-1">{{ a.n === 1 ? a.one : a.many }}</span>
                  <svg viewBox="0 0 24 24" class="h-4 w-4 shrink-0 text-ink/30" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
                </RouterLink>
              </li>
            </ul>
          </section>

          <CountdownPanel v-else-if="w.id === 'countdown' && data.countdown" :countdown="data.countdown" />

          <section v-else-if="w.id === 'pulse' && pulse" class="panel h-full" aria-labelledby="pulse-title">
            <div class="panel-head">
              <h2 id="pulse-title" class="panel-title">Who is in today</h2>
              <RouterLink to="/app/attendance?tab=team" class="panel-link">Team</RouterLink>
            </div>
            <div class="panel-body">
              <p v-if="pulse.counts.total === 0" class="text-sm text-ink/70">Nobody on this list yet.</p>
              <template v-else>
                <p class="text-sm text-ink/70">
                  <span class="readout text-lg font-bold text-ink">{{ pulse.counts.present + pulse.counts.late }} of {{ pulse.counts.total }}</span> checked in<template v-if="pulse.dayKind !== 'working'">, {{ pulse.dayKind }}</template>
                </p>
                <svg viewBox="0 0 100 6" preserveAspectRatio="none" class="mt-3 h-2 w-full overflow-hidden rounded-full bg-panel" role="img" :aria-label="`${pulse.caption}: ${describe(pulse.counts)}`">
                  <rect v-for="s in segments(pulse.counts)" :key="s.key" :x="s.x" :width="s.w" y="0" height="6" :class="FILL[s.key]" />
                </svg>
                <dl class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
                  <div v-for="k in PULSE.filter((k) => pulse!.counts[k])" :key="k" class="flex items-center gap-1.5">
                    <svg viewBox="0 0 8 8" class="h-2 w-2" aria-hidden="true"><circle cx="4" cy="4" r="4" :class="FILL[k]" /></svg>
                    <dt class="text-ink/70">{{ STATUS_META[k].label }}</dt>
                    <dd class="readout font-semibold">{{ pulse.counts[k] }}</dd>
                  </div>
                </dl>
                <p v-if="data.on_leave_today?.length" class="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-[13px] text-ink/70">
                  On leave
                  <RouterLink v-for="person in data.on_leave_today" :key="person.id" :to="`/app/people/${person.id}`" class="inline-flex items-center gap-1.5 rounded-full text-ink hover:text-flag focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flag/50">
                    <Avatar :name="person.full_name" :photo="person.photo" :size="22" />{{ person.full_name }}
                  </RouterLink>
                </p>
              </template>
            </div>
          </section>

          <section v-else-if="w.id === 'pinned'" class="panel h-full" aria-labelledby="pins-title">
            <div class="panel-head">
              <h2 id="pins-title" class="panel-title">Pinned projects</h2>
              <RouterLink to="/app/projects" class="panel-link">All projects</RouterLink>
            </div>
            <p v-if="!data.pinned_projects.length" class="panel-body text-sm text-ink/70">Pin a project and it stays here.</p>
            <ul v-else class="grid pb-2" :class="sizeOf(w.id) > 1 && 'sm:grid-cols-2'">
              <li v-for="p in data.pinned_projects" :key="p.id">
                <RouterLink :to="`/app/projects/${p.id}`" class="block px-5 py-2.5 transition-colors hover:bg-panel/50 focus-visible:bg-panel/50 focus-visible:outline-none">
                  <span class="flex items-center gap-2">
                    <span class="min-w-0 flex-1 truncate text-sm font-semibold">{{ p.name }}</span>
                    <StatusPill v-if="p.archived" status="neutral" label="Archived" />
                    <StatusPill v-else-if="p.health !== 'on_track'" :status="HEALTH[p.health]?.pill ?? 'neutral'" :label="HEALTH[p.health]?.label" />
                    <span class="readout text-[13px] text-ink/70">{{ p.progress.percent }}%</span>
                  </span>
                  <svg viewBox="0 0 100 4" preserveAspectRatio="none" class="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-panel" role="img" :aria-label="`${p.progress.done} of ${p.progress.total} issues done`">
                    <rect x="0" :width="p.progress.percent" height="4" class="fill-moss" />
                  </svg>
                  <span class="mt-1.5 block text-[13px] text-ink/70">{{ p.my_open ? `${p.my_open} assigned to you` : `${p.progress.done} of ${p.progress.total} done` }}{{ p.sprint ? `, sprint ends ${dateLabel(p.sprint.end_date)}` : p.due_date ? `, due ${dateLabel(p.due_date)}` : "" }}</span>
                </RouterLink>
              </li>
            </ul>
          </section>

          <section v-else-if="w.id === 'tasks'" class="panel h-full" aria-labelledby="tasks-title">
            <div class="panel-head">
              <h2 id="tasks-title" class="panel-title">My tasks</h2>
              <RouterLink to="/app/projects" class="panel-link">{{ data.my_tasks.open > data.my_tasks.items.length ? `All ${data.my_tasks.open}` : "Projects" }}</RouterLink>
            </div>
            <p v-if="!data.my_tasks.open" class="panel-body text-sm text-ink/70">No open tasks. Anything assigned to you shows up here, soonest due first.</p>
            <ul v-else class="pb-2">
              <li v-for="t in data.my_tasks.items" :key="t.id">
                <RouterLink :to="`/app/projects/${t.project}/work/board?issue=${t.key}`" class="flex min-h-11 items-center gap-3 px-5 py-2 transition-colors hover:bg-panel/50 focus-visible:bg-panel/50 focus-visible:outline-none">
                  <span class="min-w-0 flex-1">
                    <span class="block truncate text-sm">{{ t.title }}</span>
                    <span class="block text-xs text-ink/65">{{ t.key }}<span v-if="t.due_date" class="sm:hidden" :class="isOverdue(t) && 'font-semibold text-rust'">, {{ isOverdue(t) ? "overdue" : "due" }} {{ dateLabel(t.due_date) }}</span></span>
                  </span>
                  <span v-if="t.due_date" class="hidden shrink-0 text-[13px] sm:inline" :class="isOverdue(t) ? 'font-semibold text-rust' : 'text-ink/70'">{{ isOverdue(t) ? "Overdue, " : "Due " }}{{ dateLabel(t.due_date) }}</span>
                  <StatusPill class="hidden sm:inline-flex" :status="TASK_STATUS[t.status]?.pill ?? t.status" :label="TASK_STATUS[t.status]?.label" />
                </RouterLink>
              </li>
            </ul>
          </section>

          <section v-else-if="w.id === 'road'" class="panel h-full" aria-labelledby="route-title">
            <div class="panel-head">
              <h2 id="route-title" class="panel-title">Coming up</h2>
              <RouterLink to="/app/calendar" class="panel-link">Calendar</RouterLink>
            </div>
            <p v-if="!stations.length" class="panel-body text-sm text-ink/70">No holidays, events or leave in the next {{ data.upcoming.days }} days.</p>
            <ol v-else class="panel-body grid gap-3.5">
              <li v-for="s in stations.slice(0, 5)" :key="s.day">
                <p class="text-[13px] text-ink/70"><span class="font-semibold" :class="s.offset === 0 ? 'text-flag' : 'text-ink'">{{ stationLabel(s.offset) }}</span>, {{ fmtDay(s.day) }}</p>
                <ul class="mt-1 grid gap-1.5">
                  <li v-for="i in s.items" :key="itemKey(i)" class="min-w-0 text-sm">
                    <span class="block truncate">{{ i.title }}</span>
                    <span class="block text-xs text-ink/65">{{ itemDetail(i) }}</span>
                  </li>
                </ul>
              </li>
            </ol>
          </section>

          <section v-else-if="w.id === 'notices'" class="panel h-full" aria-labelledby="notice-title">
            <div class="panel-head">
              <h2 id="notice-title" class="panel-title">Notice board</h2>
              <RouterLink to="/app/notices" class="panel-link">{{ data.notices.unread ? `${data.notices.unread} unread` : "All notices" }}</RouterLink>
            </div>
            <p v-if="!data.notices.items.length" class="panel-body text-sm text-ink/70">Nothing posted yet.</p>
            <ul v-else class="pb-2">
              <li v-for="n in data.notices.items" :key="n.id">
                <RouterLink to="/app/notices" class="flex items-start gap-3 px-5 py-2.5 transition-colors hover:bg-panel/50 focus-visible:bg-panel/50 focus-visible:outline-none">
                  <span class="mt-1.5 h-2 w-2 shrink-0 rounded-full" :class="n.is_read ? 'bg-ink/15' : 'bg-flag'" aria-hidden="true" />
                  <span class="min-w-0 flex-1">
                    <span class="line-clamp-2 text-sm" :class="!n.is_read && 'font-semibold'"><span v-if="!n.is_read" class="sr-only">Unread: </span>{{ n.title }}</span>
                    <span class="mt-0.5 block text-xs text-ink/65">{{ fmtRel(n.publish_at) }}{{ n.category !== "general" ? `, ${CATEGORY_LABEL[n.category]}` : "" }}</span>
                  </span>
                </RouterLink>
              </li>
            </ul>
          </section>

          <section v-else-if="w.id === 'leave'" class="panel h-full" aria-labelledby="bal-title">
            <div class="panel-head">
              <h2 id="bal-title" class="panel-title">Leave balance</h2>
              <RouterLink to="/app/leave" class="panel-link">{{ data.leave.my_pending ? `${data.leave.my_pending} pending` : "My leave" }}</RouterLink>
            </div>
            <p v-if="!data.leave.balances.length" class="panel-body text-sm text-ink/70">HR hasn't set up leave types yet.</p>
            <ul v-else class="panel-body grid gap-3.5">
              <li v-for="b in data.leave.balances" :key="b.leave_type.id">
                <p class="flex items-baseline justify-between gap-3 text-sm">
                  <span class="truncate">{{ b.leave_type.name }}</span>
                  <span class="readout shrink-0 text-ink/70"><strong class="font-semibold text-ink">{{ b.remaining === null ? fmtDays(b.used) : fmtDays(b.remaining) }}</strong> {{ b.remaining === null ? "used" : `of ${fmtDays(b.quota)} left` }}</span>
                </p>
                <svg v-if="b.quota > 0" viewBox="0 0 100 4" preserveAspectRatio="none" class="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-panel" role="img" :aria-label="`${fmtDays(b.used)} used, ${fmtDays(b.pending)} pending, of ${fmtDays(b.quota)}`">
                  <rect x="0" :width="balanceBar(b).used" height="4" class="fill-river" />
                  <rect :x="balanceBar(b).used" :width="balanceBar(b).pending" height="4" class="fill-contour" />
                </svg>
              </li>
            </ul>
          </section>

          <PunchCard v-else-if="w.id === 'punch'" @changed="load" />
          <TodoWidget v-else-if="w.id === 'todos'" :initial="data.todos" class="h-full" />
          <ManageWidget v-else-if="w.id === 'manage'" class="h-full" />
          <section v-else-if="w.id === 'clocks'" class="panel h-full" aria-labelledby="clock-title">
            <div class="panel-head"><h2 id="clock-title" class="panel-title">World clocks</h2></div>
            <div class="panel-body"><WorldClocks class="!flex flex-wrap" /></div>
          </section>
        </div>
      </li>
    </ol>
  </div>
</template>

<style scoped>
@reference "../../assets/Tailwind.css";
.tool {
  @apply grid h-8 min-w-8 place-items-center rounded-md text-ink/75 hover:bg-sheet hover:text-ink disabled:opacity-30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flag/50;
}
</style>
