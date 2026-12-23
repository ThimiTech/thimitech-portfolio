<script setup lang="ts">
// HR: look up anyone's leave balances for a year and add or take off days (carry-over, compensation, corrections).
import { computed, onMounted, reactive, ref, watch } from "vue";
import api from "@/api/api";
import { useAuth } from "@/stores/auth";
import Modal from "../ui/Modal.vue";
import { confirmDialog } from "../ui/confirm";
import { toast } from "../ui/toast";
import { errorMessage } from "../pm/pm";
import { fmtDays, type Balance, type BalancesResponse } from "./leave";

interface Person { id: number; full_name: string; email: string }
interface Adjustment { id: number; leave_type: number; leave_type_name: string; year: number; days: number; reason: string; created_by_name: string; created_at: string }

const emit = defineEmits<{ changed: [] }>();
const { user, hasRole } = useAuth();
const people = ref<Person[]>([]);
const who = ref<number | null>(null);
const year = ref(new Date().getFullYear());
const balances = ref<Balance[]>([]);
const adjustments = ref<Adjustment[]>([]);
const loading = ref(false);
const isSelf = computed(() => who.value === user.value?.id && !hasRole("super_admin"));

onMounted(async () => {
  people.value = (await api.get<Person[]>("org/people/", { params: { is_active: true } }).catch(() => ({ data: [] as Person[] }))).data;
});
async function load() {
  if (!who.value) return;
  loading.value = true;
  try {
    const [b, a] = await Promise.all([
      api.get<BalancesResponse>("leave/balances/", { params: { user: who.value, year: year.value } }),
      api.get<Adjustment[]>("leave/adjustments/", { params: { user: who.value, year: year.value } }),
    ]);
    balances.value = b.data.balances;
    adjustments.value = a.data;
  } catch (e) {
    toast.error(errorMessage(e));
  } finally {
    loading.value = false;
  }
}
watch([who, year], load);

const form = reactive({ open: false, leave_type: 0, name: "", days: 1, sign: 1 as 1 | -1, reason: "", error: "" });
function adjust(b: Balance) {
  Object.assign(form, { open: true, leave_type: b.leave_type.id, name: b.leave_type.name, days: 1, sign: 1, reason: "", error: "" });
}
async function save() {
  try {
    await api.post("leave/adjustments/", { user: who.value, leave_type: form.leave_type, year: year.value, days: form.sign * form.days, reason: form.reason });
    form.open = false;
    toast.success("Balance updated. They've been notified.");
    await load();
    emit("changed");
  } catch (e) {
    form.error = errorMessage(e);
  }
}
async function undo(a: Adjustment) {
  if (!(await confirmDialog({ title: "Undo this adjustment?", body: `${a.days > 0 ? "+" : ""}${a.days} day(s) of ${a.leave_type_name}: ${a.reason}`, confirmLabel: "Undo" }))) return;
  await api.delete(`leave/adjustments/${a.id}/`).then(load).catch((e) => toast.error(errorMessage(e)));
  emit("changed");
}
</script>

<template>
  <section class="grid grid-cols-1 gap-4" aria-labelledby="bal-admin">
    <div class="flex flex-wrap items-end gap-3">
      <div>
        <h2 id="bal-admin" class="text-lg font-semibold">Leave balances</h2>
        <p class="text-sm text-ink/70">Look up anyone's allowance and add or take off days, e.g. carry-over or a day off in lieu.</p>
      </div>
      <span class="flex-1" />
      <label class="field"><span class="ledger-label">Person</span>
        <select v-model="who" class="input w-60"><option :value="null" disabled>Choose someone</option>
          <option v-for="p in people" :key="p.id" :value="p.id">{{ p.full_name || p.email }}</option></select></label>
      <label class="field"><span class="ledger-label">Year</span><input v-model.number="year" type="number" min="2000" max="2200" class="input w-24" /></label>
    </div>
    <p v-if="!who" class="panel p-5 text-sm text-ink/70">Choose a person to see their balances.</p>
    <template v-else>
      <p v-if="isSelf" class="rounded-lg border border-contour/40 bg-contour/10 px-3 py-2 text-sm text-contour-ink">You can see your own balances here, but another HR admin has to adjust them.</p>
      <div class="panel relative overflow-x-auto" :aria-busy="loading">
        <table class="ledger-table text-[13px]">
          <thead><tr><th>Leave type</th><th class="text-right">Allowance</th><th class="text-right">Adjusted</th><th class="text-right">Used</th><th class="text-right">Pending</th><th class="text-right">Left</th><th><span class="sr-only">Actions</span></th></tr></thead>
          <tbody>
            <tr v-for="b in balances" :key="b.leave_type.id">
              <td>{{ b.leave_type.name }}<span v-if="!b.leave_type.is_paid" class="ml-1 text-xs text-ink/65">unpaid</span></td>
              <td class="readout text-right">{{ b.remaining === null ? "—" : fmtDays(b.quota) }}</td>
              <td class="readout text-right" :class="b.adjusted ? (b.adjusted > 0 ? 'text-moss' : 'text-rust') : 'text-ink/65'">{{ b.adjusted ? (b.adjusted > 0 ? "+" : "") + fmtDays(b.adjusted) : "—" }}</td>
              <td class="readout text-right">{{ fmtDays(b.used) }}</td>
              <td class="readout text-right text-ink/70">{{ fmtDays(b.pending) }}</td>
              <td class="readout text-right font-medium">{{ b.remaining === null ? "no limit" : fmtDays(b.remaining) }}</td>
              <td class="text-right"><button class="btn-ghost btn-sm" :disabled="isSelf" @click="adjust(b)">Adjust</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="adjustments.length">
        <p class="ledger-label mb-2">Adjustments in {{ year }}</p>
        <ul class="grid gap-1.5">
          <li v-for="a in adjustments" :key="a.id" class="panel flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm">
            <span class="readout w-14 font-medium" :class="a.days > 0 ? 'text-moss' : 'text-rust'">{{ a.days > 0 ? "+" : "" }}{{ fmtDays(a.days) }}</span>
            <span class="min-w-0 flex-1">{{ a.leave_type_name }} · {{ a.reason }}<span class="block text-xs text-ink/65">by {{ a.created_by_name }} · {{ new Date(a.created_at).toLocaleDateString("en-GB") }}</span></span>
            <button v-if="!isSelf" type="button" class="text-xs text-ink/65 hover:text-rust" @click="undo(a)">Undo</button>
          </li>
        </ul>
      </div>
    </template>

    <Modal :open="form.open" :title="`Adjust ${form.name} · ${year}`" @close="form.open = false">
      <form class="grid grid-cols-1 gap-4" @submit.prevent="save">
        <div class="flex items-end gap-3">
          <div class="flex rounded-lg border border-ink/15 p-0.5" role="radiogroup" aria-label="Add or take off">
            <button v-for="o in ([[1, 'Add days'], [-1, 'Take off days']] as const)" :key="o[0]" type="button" role="radio" :aria-checked="form.sign === o[0]"
              class="rounded-md px-3 py-1 text-sm" :class="form.sign === o[0] ? 'bg-flag/12 font-semibold text-flag' : 'text-ink/70'" @click="form.sign = o[0]">{{ o[1] }}</button>
          </div>
          <label class="field"><span class="ledger-label">Days</span><input v-model.number="form.days" type="number" min="0.5" max="366" step="0.5" class="input w-24" required /></label>
        </div>
        <label class="field"><span class="ledger-label">Reason (they will see it)</span><input v-model="form.reason" class="input" required maxlength="300" placeholder="e.g. 3 days carried over from 2025" /></label>
        <p v-if="form.error" role="alert" class="text-sm text-rust">{{ form.error }}</p>
        <button class="btn-ink justify-self-end">Save adjustment</button>
      </form>
    </Modal>
  </section>
</template>
