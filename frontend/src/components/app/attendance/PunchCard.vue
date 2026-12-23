<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import api from "@/api/api";
import StatusPill from "../ui/StatusPill.vue";
import { errMsg, fmtDay, fmtElapsed, fmtMinutes, fmtTime, type AttendanceRecord, type TodayResponse, type WorkMode } from "./attendance";

const emit = defineEmits<{ changed: [] }>();

const today = ref<TodayResponse | null>(null);
const loading = ref(true);
const loadError = ref("");
const busy = ref(false);
const actionError = ref("");
const mode = ref<WorkMode>("office");
const note = ref("");

// Live clock, corrected by the server's clock so the "late" hint matches the backend.
const skew = ref(0);
const now = ref(Date.now());
let timer: number | undefined;
onMounted(() => {
  timer = window.setInterval(() => (now.value = Date.now() + skew.value), 1000);
  load();
});
onBeforeUnmount(() => clearInterval(timer));

async function load() {
  loading.value = !today.value;
  loadError.value = "";
  try {
    const { data } = await api.get<TodayResponse>("attendance/today/");
    today.value = data;
    skew.value = new Date(data.server_time).getTime() - Date.now();
    now.value = Date.now() + skew.value;
    if (data.record) mode.value = data.record.work_mode;
  } catch (e) {
    loadError.value = errMsg(e, "Couldn't load today's attendance.");
  } finally {
    loading.value = false;
  }
}

const rec = computed(() => today.value?.record ?? null);
const clock = computed(() => fmtTime(new Date(now.value).toISOString(), true));

type State = "leave" | "ready" | "working" | "done" | "closed";
const state = computed<State>(() => {
  const t = today.value;
  if (!t) return "closed";
  if (t.on_leave || rec.value?.status === "on_leave") return "leave";
  if (rec.value?.check_in && !rec.value.check_out) return "working";
  if (rec.value?.check_out) return "done";
  return t.can_check_in ? "ready" : "closed";
});

const elapsed = computed(() => {
  const r = rec.value;
  if (!r?.check_in) return 0;
  return now.value - new Date(r.check_in).getTime();
});

const lateHint = computed(
  // Second precision, like the backend: 10:15:01 is already late when late_after is 10:15.
  () => state.value === "ready" && !!today.value?.is_working_day && clock.value > `${today.value.policy.late_after}:00`,
);

const dayNote = computed(() => {
  const t = today.value;
  if (!t || t.is_working_day) return "";
  return t.day_kind === "holiday" ? `${t.holiday_name ?? "Holiday"}` : "Weekend";
});

async function punch(kind: "check-in" | "check-out") {
  busy.value = true;
  actionError.value = "";
  try {
    const body = kind === "check-in" ? { work_mode: mode.value, note: note.value.trim() } : { note: note.value.trim() };
    const { data } = await api.post<AttendanceRecord>(`attendance/${kind}/`, body);
    // Show the returned record immediately, then reconcile flags from /today/.
    if (today.value) today.value = { ...today.value, record: data, can_check_in: false, can_check_out: kind === "check-in" };
    note.value = "";
    emit("changed");
    load();
  } catch (e) {
    actionError.value = errMsg(e);
    load();
  } finally {
    busy.value = false;
  }
}

</script>

<template>
  <section class="panel" aria-labelledby="punch-title">
    <h2 id="punch-title" class="sr-only">Today's attendance</h2>

    <div v-if="loading" class="flex items-center gap-6 px-5 py-5" aria-busy="true" aria-label="Loading today's attendance">
      <div class="h-9 w-32 rounded-lg bg-panel motion-safe:animate-pulse" />
      <div class="h-4 w-44 rounded bg-panel motion-safe:animate-pulse" />
      <div class="ml-auto h-10 w-28 rounded-lg bg-panel motion-safe:animate-pulse" />
    </div>

    <div v-else-if="loadError" class="flex flex-col items-start gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between" role="alert">
      <p class="text-sm text-ink/80">{{ loadError }}</p>
      <button type="button" class="btn-ghost btn-sm" @click="load">Try again</button>
    </div>

    <template v-else-if="today">
      <div class="flex flex-col gap-x-8 gap-y-4 px-5 py-4 lg:flex-row lg:items-center">
        <!-- The time, and where I stand today -->
        <div class="flex min-w-0 flex-1 flex-wrap items-center gap-x-5 gap-y-1">
          <p v-if="state === 'working'" class="text-[32px] leading-none font-bold tracking-tight tabular-nums" role="timer" aria-label="Time worked so far">{{ fmtElapsed(elapsed) }}</p>
          <p v-else-if="state === 'done' && rec" class="text-[32px] leading-none font-bold tracking-tight tabular-nums">{{ fmtMinutes(rec.worked_minutes) }}</p>
          <p v-else class="text-[32px] leading-none font-bold tracking-tight tabular-nums">{{ clock }}</p>

          <div class="min-w-0" aria-live="polite">
            <p class="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
              <template v-if="state === 'leave'">You're on leave today</template>
              <template v-else-if="state === 'ready'">Not checked in yet</template>
              <template v-else-if="state === 'working' && rec">Checked in at {{ fmtTime(rec.check_in) }}</template>
              <template v-else-if="state === 'done'">Day finished</template>
              <template v-else>Today is recorded by HR</template>
              <StatusPill v-if="rec" :status="rec.status" />
              <StatusPill v-if="dayNote" status="holiday" :label="dayNote" />
            </p>
            <p class="mt-0.5 text-[13px] text-ink/70">
              <template v-if="state === 'leave' && today.leave">{{ today.leave.leave_type }}, {{ fmtDay(today.leave.start_date) }} to {{ fmtDay(today.leave.end_date) }}. No check-in needed.</template>
              <template v-else-if="state === 'ready' && lateHint">It's past {{ today.policy.late_after }}, so this will be marked late.</template>
              <template v-else-if="state === 'ready' && !today.is_working_day">Not a working day. Checking in counts as extra time.</template>
              <template v-else-if="state === 'ready'">Work hours {{ today.policy.work_start }} to {{ today.policy.work_end }}. Late after {{ today.policy.late_after }}.</template>
              <template v-else-if="state === 'working' && rec">Working from {{ rec.work_mode === "remote" ? "home" : "the office" }}, until {{ today.policy.work_end }}</template>
              <template v-else-if="state === 'done' && rec">In {{ fmtTime(rec.check_in) }}, out {{ fmtTime(rec.check_out) }}<template v-if="rec.note">. “{{ rec.note }}”</template></template>
              <template v-else>Ask HR if it looks wrong.</template>
            </p>
          </div>
        </div>

        <!-- One action -->
        <form v-if="state === 'ready'" class="flex flex-wrap items-center gap-2 sm:flex-nowrap" @submit.prevent="punch('check-in')">
          <fieldset class="segmented shrink-0">
            <legend class="sr-only">Working from</legend>
            <label
              v-for="m in (['office', 'remote'] as const)"
              :key="m"
              class="capitalize has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-flag/50"
              :class="mode === m && 'is-on'"
            >
              <input v-model="mode" type="radio" name="work_mode" :value="m" class="sr-only" />{{ m }}
            </label>
          </fieldset>
          <label for="punch-note" class="sr-only">Note (optional)</label>
          <input id="punch-note" v-model="note" maxlength="255" class="input min-w-0 flex-1 basis-40 sm:w-52" placeholder="Add a note (optional)" />
          <button type="submit" class="btn-primary w-full sm:w-auto" :disabled="busy">{{ busy ? "Checking in…" : "Check in" }}</button>
        </form>
        <form v-else-if="state === 'working' && rec" class="flex flex-wrap items-center gap-2 sm:flex-nowrap" @submit.prevent="punch('check-out')">
          <label for="out-note" class="sr-only">Note (optional)</label>
          <input id="out-note" v-model="note" maxlength="255" class="input min-w-0 flex-1 basis-56 sm:w-64" :placeholder="rec.note || 'What did you get done today?'" />
          <button type="submit" class="btn-primary w-full sm:w-auto" :disabled="busy">{{ busy ? "Checking out…" : "Check out" }}</button>
        </form>
      </div>
      <p v-if="actionError" class="mx-5 mb-4 rounded-lg bg-rust/10 px-3 py-2 text-sm text-rust" role="alert">{{ actionError }}</p>
    </template>
  </section>
</template>
