<script setup lang="ts">
import { computed, ref } from "vue";
import api from "@/api/api";
import { confirmDialog } from "../ui/confirm";
import { toast } from "../ui/toast";
import RecordEditor from "./RecordEditor.vue";
import {
  STATUS_META, errMsg, fmtDay, fmtMinutes, fmtTime, todayNPT,
  type AttendanceRecord, type MeDay, type PersonMonthResponse, type RecordStatus,
} from "./attendance";

/** One person's month, a row per day. HR sets a day with one click (Present / Late / Absent), opens the full
 *  editor for times and notes, or resets a day back to the automatic rules. */
const props = defineProps<{ data: PersonMonthResponse; loading: boolean }>();
const emit = defineEmits<{ changed: [] }>();

const today = todayNPT();
const byDate = computed(() => new Map(props.data.records.map((r) => [r.date, r])));
const QUICK: RecordStatus[] = ["present", "late", "absent"];
const busy = ref<string | null>(null); // date being saved

const editable = (d: MeDay) => props.data.can_edit && d.date <= today && !(props.data.join_date && d.date < props.data.join_date);

async function setStatus(d: MeDay, status: RecordStatus) {
  const rec = byDate.value.get(d.date);
  if (rec?.status === status || busy.value) return;
  busy.value = d.date;
  try {
    if (rec) await api.patch(`attendance/records/${rec.id}/`, { status });
    else await api.post("attendance/records/", { user: props.data.user.id, date: d.date, status, work_mode: "office" });
    emit("changed");
  } catch (e) {
    toast.error(errMsg(e, "Couldn't save that day."));
  } finally {
    busy.value = null;
  }
}

async function reset(d: MeDay) {
  const rec = byDate.value.get(d.date);
  if (!rec) return;
  const ok = await confirmDialog({
    title: `Reset ${fmtDay(d.date, { weekday: "short", day: "numeric", month: "short" })}?`,
    body: "This deletes the record for the day, including any check-in times. The day then follows the usual rules: weekend, holiday, approved leave, or absent.",
    confirmLabel: "Reset day",
    danger: true,
  });
  if (!ok) return;
  busy.value = d.date;
  try {
    await api.delete(`attendance/records/${rec.id}/`);
    emit("changed");
  } catch (e) {
    toast.error(errMsg(e, "Couldn't reset that day."));
  } finally {
    busy.value = null;
  }
}

const editing = ref<{ date: string; record: AttendanceRecord | null } | null>(null);
function onSaved() {
  editing.value = null;
  emit("changed");
}

const s = computed(() => props.data.summary);
const quickClass: Record<string, string> = {
  present: "bg-moss/85 text-paper border-moss/85",
  late: "bg-contour text-ink border-contour",
  absent: "bg-rust/85 text-paper border-rust/85",
};
</script>

<template>
  <section class="panel" aria-labelledby="sheet-title" :aria-busy="loading">
    <div class="panel-head flex-wrap gap-3">
      <div>
        <h2 id="sheet-title" class="font-display text-base">Attendance sheet</h2>
        <p class="mt-0.5 text-xs text-ink/50">
          <template v-if="data.can_edit">Click Present, Late or Absent to set a day. The pencil edits times and notes.</template>
          <template v-else>Read-only. HR admins can change days.</template>
        </p>
      </div>
      <dl class="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        <div class="flex gap-1.5"><dt class="text-ink/55">Present</dt><dd class="readout text-moss">{{ s.present }}</dd></div>
        <div class="flex gap-1.5"><dt class="text-ink/55">Late</dt><dd class="readout text-contour-ink">{{ s.late }}</dd></div>
        <div class="flex gap-1.5"><dt class="text-ink/55">Absent</dt><dd class="readout text-rust">{{ s.absent }}</dd></div>
        <div class="flex gap-1.5"><dt class="text-ink/55">On leave</dt><dd class="readout text-sky">{{ s.on_leave }}</dd></div>
        <div class="flex gap-1.5"><dt class="text-ink/55">Hours</dt><dd class="readout">{{ fmtMinutes(s.worked_minutes_total) }}</dd></div>
      </dl>
    </div>

    <div class="relative overflow-x-auto" :class="loading ? 'opacity-60' : ''">
      <table class="w-full border-collapse text-[13px]">
        <caption class="sr-only">Attendance of {{ data.user.full_name }}, one row per day</caption>
        <thead>
          <tr class="text-left">
            <th scope="col" class="ledger-label border-b border-ink/15 px-4 py-2">Day</th>
            <th scope="col" class="ledger-label border-b border-ink/15 px-2 py-2">Status</th>
            <th scope="col" class="ledger-label hidden border-b border-ink/15 px-2 py-2 md:table-cell">In – out</th>
            <th scope="col" class="ledger-label hidden border-b border-ink/15 px-2 py-2 text-right md:table-cell">Hours</th>
            <th scope="col" class="border-b border-ink/15 px-4 py-2"><span :class="data.can_edit ? 'ledger-label' : 'sr-only'">{{ data.can_edit ? "Set day" : "Note" }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="d in data.days"
            :key="d.date"
            class="border-b border-dashed border-ink/10"
            :class="[d.kind !== 'working' && 'bg-panel/40', d.date === today && 'bg-flag/[0.04]']"
          >
            <th scope="row" class="py-1.5 pr-2 pl-4 text-left font-normal whitespace-nowrap">
              <span class="readout" :class="d.kind !== 'working' ? 'text-ink/45' : 'text-ink'">{{ fmtDay(d.date) }}</span>
              <span v-if="d.holiday_name" class="block max-w-[11rem] truncate text-[11px] text-sky" :title="d.holiday_name">{{ d.holiday_name }}</span>
            </th>
            <td class="px-2 py-1.5 whitespace-nowrap">
              <span v-if="d.status" class="inline-flex items-center gap-1.5">
                <span class="inline-flex h-6 min-w-6 items-center justify-center rounded px-1 font-mono text-[10px] font-medium" :class="STATUS_META[d.status].cell" aria-hidden="true">{{ STATUS_META[d.status].letter }}</span>
                <span class="text-ink/75">{{ STATUS_META[d.status].label }}</span>
              </span>
              <span v-else class="text-ink/30">{{ d.date > today ? "upcoming" : "not employed yet" }}</span>
              <span v-if="byDate.get(d.date)?.source === 'hr'" class="ml-1.5 text-[10.5px] text-ink/40" title="Set or corrected by HR">HR</span>
            </td>
            <td class="readout hidden px-2 py-1.5 whitespace-nowrap text-ink/70 md:table-cell">
              <template v-if="byDate.get(d.date)?.check_in">{{ fmtTime(byDate.get(d.date)!.check_in) }}–{{ fmtTime(byDate.get(d.date)!.check_out).replace("—", "") }}</template>
            </td>
            <td class="readout hidden px-2 py-1.5 text-right whitespace-nowrap text-ink/70 md:table-cell">{{ byDate.get(d.date)?.worked_minutes != null ? fmtMinutes(byDate.get(d.date)!.worked_minutes) : "" }}</td>
            <td class="py-1 pr-3 pl-2">
              <div v-if="editable(d)" class="flex items-center justify-end gap-0.5">
                <div class="inline-flex overflow-hidden rounded-md border border-ink/15" role="group" :aria-label="`Set ${fmtDay(d.date)}`">
                  <button
                    v-for="q in QUICK"
                    :key="q"
                    type="button"
                    class="border-l border-ink/10 px-2 py-1 text-[11.5px] first:border-l-0 focus-visible:z-10 focus-visible:ring-2 focus-visible:ring-flag focus-visible:outline-none disabled:cursor-wait"
                    :class="byDate.get(d.date)?.status === q ? quickClass[q] : 'text-ink/60 hover:bg-panel hover:text-ink'"
                    :aria-pressed="byDate.get(d.date)?.status === q"
                    :disabled="busy === d.date"
                    @click="setStatus(d, q)"
                  >{{ STATUS_META[q].label }}</button>
                </div>
                <button
                  type="button"
                  class="rounded p-1.5 text-ink/50 hover:bg-panel hover:text-ink focus-visible:ring-2 focus-visible:ring-flag focus-visible:outline-none"
                  :aria-label="`Edit times and note for ${fmtDay(d.date)}`"
                  title="Times, work mode, note"
                  @click="editing = { date: d.date, record: byDate.get(d.date) ?? null }"
                >
                  <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" /></svg>
                </button>
                <button
                  v-if="byDate.get(d.date)"
                  type="button"
                  class="rounded p-1.5 text-ink/50 hover:bg-panel hover:text-rust focus-visible:ring-2 focus-visible:ring-flag focus-visible:outline-none"
                  :aria-label="`Reset ${fmtDay(d.date)} to automatic`"
                  title="Reset to automatic"
                  :disabled="busy === d.date"
                  @click="reset(d)"
                >
                  <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5" /></svg>
                </button>
              </div>
              <p v-else-if="byDate.get(d.date)?.note" class="max-w-[16rem] truncate text-right text-xs text-ink/50" :title="byDate.get(d.date)!.note">{{ byDate.get(d.date)!.note }}</p>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <RecordEditor
      v-if="data.can_edit"
      :open="!!editing"
      :user="data.user"
      :date="editing?.date ?? today"
      :record="editing?.record ?? null"
      @close="editing = null"
      @saved="onSaved"
    />
  </section>
</template>
