<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import api from '@/api/api'
import StatusPill from '../ui/StatusPill.vue'
import { confirmDialog } from '../ui/confirm'
import { toast } from '../ui/toast'
import { errorMessage } from '../pm/pm'
import { todayNPT } from '../attendance/attendance'
import { PAYMENT_METHODS, amount, dateLabel, monthLabel, type MonthPay, type PayAttendance, type PaymentMethod, type Payslip, type SalaryPayment } from './finance'

/** One person's pay for one month: what attendance gives now, the payslip, and the money paid against it. */
const props = defineProps<{ employee: number; name: string; period: string; refreshKey: number }>()
const emit = defineEmits<{ changed: [] }>()

const data = ref<MonthPay | null>(null)
const loading = ref(true)
const loadError = ref('')
const busy = ref(false)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    data.value = (await api.get<MonthPay>('finance/payslips/month/', { params: { employee: props.employee, period: props.period } })).data
    resetForm()
  } catch (e) {
    loadError.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}
watch(() => [props.employee, props.period, props.refreshKey], load, { immediate: true })

const slip = computed(() => data.value?.payslip ?? null)
const preview = computed(() => data.value?.preview ?? null)
const att = (s: Payslip) => (s.attendance && 'working_days' in s.attendance ? (s.attendance as PayAttendance) : null)
/** Figures shown: the payslip's once it exists, else the live preview. */
const days = computed<PayAttendance | null>(() => (slip.value ? att(slip.value) : preview.value))
const fig = computed(() => slip.value ?? preview.value)
const fmtD = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1))
const ssf = computed(() => !!data.value?.salary?.ssf_enrolled)

/** The payslip no longer matches attendance (days were changed after it was made). */
const stale = computed(() => {
  if (!slip.value || !preview.value || slip.value.status === 'void') return false
  const a = att(slip.value)
  return !!a && (a.days_worked !== preview.value.days_worked || a.working_days !== preview.value.working_days) // hand-entered days are left alone
})

async function post(path: string, body: object | undefined, done: string) {
  busy.value = true
  try {
    await api.post(path, body)
    toast.success(done)
    await load()
    emit('changed')
  } catch (e) {
    toast.error(errorMessage(e))
  } finally {
    busy.value = false
  }
}
const generate = () =>
  post('finance/payslips/generate/', { salary: data.value!.salary!.id, period: props.period, from_attendance: true }, 'Draft payslip created from attendance.')
const recalc = () => post(`finance/payslips/${slip.value!.id}/recalculate-attendance/`, undefined, 'Payslip worked out again from attendance.')
async function issue() {
  const ok = await confirmDialog({ title: `Issue ${props.name}'s payslip?`, body: `${props.name} is notified and can see it under My pay. Its amounts are locked.`, confirmLabel: 'Issue' })
  if (ok) post(`finance/payslips/${slip.value!.id}/issue/`, undefined, 'Payslip issued.')
}
async function reopen() {
  const ok = await confirmDialog({ title: 'Reopen as a draft?', body: `${props.name} stops seeing it until it is issued again. You can then recalculate it.`, confirmLabel: 'Reopen' })
  if (ok) post(`finance/payslips/${slip.value!.id}/reopen/`, undefined, 'Payslip is a draft again.')
}

// ---- payments
const form = reactive({ amount: '', paid_on: todayNPT(), method: 'bank' as PaymentMethod, reference: '', note: '' })
const formError = ref('')
function resetForm() {
  Object.assign(form, { amount: slip.value ? slip.value.balance : '', paid_on: todayNPT(), reference: '', note: '' })
  formError.value = ''
}
const canPay = computed(() => !!data.value?.can_manage && !!slip.value && ['draft', 'issued'].includes(slip.value.status) && Number(slip.value.balance) > 0)
const paidPct = computed(() => (slip.value && Number(slip.value.net) > 0 ? Math.min(100, (100 * Number(slip.value.paid_amount)) / Number(slip.value.net)) : 0))

async function pay() {
  if (!slip.value) return
  if (slip.value.status === 'draft') {
    const ok = await confirmDialog({
      title: 'Issue the payslip with this payment?',
      body: `It is still a draft. Recording money paid issues it (${props.name} is notified) and locks its amounts.`,
      confirmLabel: 'Issue and record',
    })
    if (!ok) return
  }
  busy.value = true
  formError.value = ''
  try {
    await api.post<SalaryPayment>('finance/salary-payments/', { payslip: slip.value.id, ...form })
    toast.success(Number(form.amount) >= Number(slip.value.balance) ? 'Payment recorded. The payslip is fully paid.' : 'Payment recorded.')
    await load()
    emit('changed')
  } catch (e) {
    formError.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
async function removePayment(p: SalaryPayment) {
  const ok = await confirmDialog({
    title: `Remove the ${amount(p.amount)} payment?`,
    body: `Only for a payment logged by mistake. ${slip.value?.status === 'paid' ? 'The payslip goes back to issued (unpaid balance). ' : ''}The removal stays in the audit trail.`,
    confirmLabel: 'Remove payment',
    danger: true,
  })
  if (!ok) return
  busy.value = true
  try {
    await api.delete(`finance/salary-payments/${p.id}/`)
    toast.success('Payment removed.')
    await load()
    emit('changed')
  } catch (e) {
    toast.error(errorMessage(e))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="panel" aria-labelledby="pay-title" :aria-busy="loading">
    <div class="panel-head">
      <div>
        <h2 id="pay-title" class="font-display text-base">Salary · {{ monthLabel(period) }}</h2>
        <p class="mt-0.5 text-xs text-ink/50">
          {{ slip ? 'From the payslip' : 'Worked out live from attendance and leave' }}. Late days are shown, never deducted.
        </p>
      </div>
      <StatusPill v-if="slip" :status="slip.status" />
    </div>

    <div v-if="loading && !data" class="space-y-2 p-5">
      <div v-for="i in 5" :key="i" class="h-6 animate-pulse rounded bg-panel/50" />
    </div>
    <div v-else-if="loadError" class="p-5 text-sm text-rust" role="alert">
      {{ loadError }} <button type="button" class="btn-ghost btn-sm ml-2" @click="load">Retry</button>
    </div>
    <div v-else-if="data && !data.salary" class="space-y-3 p-5 text-sm text-ink/70">
      <p>{{ name }} has no salary structure yet, so there is nothing to work out.</p>
      <RouterLink to="/app/finance?tab=payroll" class="btn-ghost btn-sm">Set up salary in Payroll</RouterLink>
    </div>
    <div v-else-if="data && !fig" class="space-y-3 p-5 text-sm text-ink/70">
      <p>{{ name }}'s salary {{ data.salary!.active ? `starts on ${dateLabel(data.salary!.effective_from)}` : 'structure is inactive' }}, so there is no pay for {{ monthLabel(period) }}.</p>
    </div>

    <div v-else-if="data && fig" class="space-y-5 p-5" :class="loading ? 'opacity-60' : ''">
      <!-- days -->
      <div v-if="days" class="rounded-lg border border-dashed border-ink/15 p-3 text-sm">
        <p class="flex items-baseline justify-between gap-2">
          <span class="text-ink/65">Paid days</span>
          <span class="readout text-base font-medium text-ink">{{ fmtD(days.days_worked) }} / {{ days.working_days }}</span>
        </p>
        <ul class="mt-1.5 space-y-0.5 text-xs text-ink/60">
          <li v-if="days.absent" class="text-rust">− {{ fmtD(days.absent) }} absent</li>
          <li v-if="days.unpaid_leave" class="text-rust">− {{ fmtD(days.unpaid_leave) }} unpaid leave</li>
          <li v-if="days.before_joining">− {{ days.before_joining }} before joining</li>
          <li v-if="days.paid_leave">{{ fmtD(days.paid_leave) }} paid leave (paid)</li>
          <li v-if="days.late">{{ days.late }} late (not deducted)</li>
          <li v-if="!days.absent && !days.unpaid_leave && !days.before_joining">Full attendance</li>
        </ul>
      </div>
      <p v-else class="text-xs text-ink/55">This payslip's days were entered by hand, not from attendance.</p>

      <!-- money -->
      <dl class="space-y-1.5 text-sm">
        <div class="flex justify-between gap-3"><dt class="text-ink/60">Basic + allowances (full month)</dt><dd class="readout">{{ amount(Number(fig.basic) + Number(fig.allowances)) }}</dd></div>
        <div class="flex justify-between gap-3"><dt class="text-ink/60">Earned for the days</dt><dd class="readout">{{ amount(fig.earned) }}</dd></div>
        <div v-if="slip && Number(slip.bonus)" class="flex justify-between gap-3"><dt class="text-ink/60">Bonus</dt><dd class="readout">{{ amount(slip.bonus) }}</dd></div>
        <div v-if="Number(fig.ssf_employee)" class="flex justify-between gap-3"><dt class="text-ink/60">SSF 11%</dt><dd class="readout text-rust">− {{ amount(fig.ssf_employee) }}</dd></div>
        <div v-if="Number(fig.tds)" class="flex justify-between gap-3"><dt class="text-ink/60">{{ ssf ? 'TDS' : 'SST 1%' }}</dt><dd class="readout text-rust">− {{ amount(fig.tds) }}</dd></div>
        <div v-if="Number(fig.deductions)" class="flex justify-between gap-3"><dt class="text-ink/60">Other deductions</dt><dd class="readout text-rust">− {{ amount(fig.deductions) }}</dd></div>
        <div class="flex items-baseline justify-between gap-3 border-t border-ink/15 pt-2">
          <dt class="font-medium text-ink">Net pay</dt><dd class="readout text-xl font-medium text-ink">{{ amount(fig.net) }}</dd>
        </div>
        <div v-if="Number(fig.ssf_employer)" class="flex justify-between gap-3 text-xs"><dt class="text-ink/50">Company SSF 20% (on top)</dt><dd class="readout text-ink/50">{{ amount(fig.ssf_employer) }}</dd></div>
      </dl>

      <!-- payslip state -->
      <div v-if="stale" class="rounded-lg border border-contour/40 bg-contour/10 p-3 text-sm" role="status">
        <p class="text-ink/80">Attendance changed since this payslip was made: it now gives <b class="readout">{{ fmtD(preview!.days_worked) }}</b> paid days and <b class="readout">{{ amount(preview!.net) }}</b> net.</p>
        <div v-if="data.can_manage" class="mt-2">
          <button v-if="slip!.status === 'draft'" type="button" class="btn-ghost btn-sm" :disabled="busy" @click="recalc">Recalculate from attendance</button>
          <button v-else-if="slip!.status === 'issued' && !slip!.payments.length" type="button" class="btn-ghost btn-sm" :disabled="busy" @click="reopen">Reopen to correct</button>
          <p v-else class="text-xs text-ink/55">Money has been paid against it. To change it, remove the payments, or adjust next month.</p>
        </div>
      </div>

      <p v-if="!data.can_manage" class="text-xs text-ink/55">This is your own pay: another admin creates, issues and pays it.</p>
      <div v-else-if="!slip" class="flex flex-wrap items-center gap-2">
        <button type="button" class="btn-ink btn-sm" :disabled="busy || !data.salary_effective" @click="generate">Create payslip</button>
        <span class="text-xs text-ink/55">Saves these figures as a draft. Nothing is sent yet.</span>
      </div>
      <div v-else-if="slip.status === 'draft'" class="flex flex-wrap items-center gap-2">
        <button type="button" class="btn-ink btn-sm" :disabled="busy" @click="issue">Issue payslip</button>
        <RouterLink :to="{ path: '/app/finance', query: { tab: 'payroll' } }" class="btn-ghost btn-sm">Edit bonus or deductions in Payroll</RouterLink>
      </div>

      <!-- payments -->
      <div v-if="slip && slip.status !== 'void'" class="space-y-3 border-t border-ink/10 pt-4">
        <div class="flex items-baseline justify-between gap-2">
          <h3 class="ledger-label">Payments</h3>
          <p class="text-xs text-ink/60">Paid <span class="readout text-ink">{{ amount(slip.paid_amount) }}</span> · left <span class="readout" :class="Number(slip.balance) > 0 ? 'text-rust' : 'text-moss'">{{ amount(slip.balance) }}</span></p>
        </div>
        <div class="h-1.5 overflow-hidden rounded-full bg-panel" role="progressbar" :aria-valuenow="Math.round(paidPct)" aria-valuemin="0" aria-valuemax="100" :aria-label="`${Math.round(paidPct)}% paid`">
          <div class="h-full bg-moss transition-[width]" :style="{ width: `${paidPct}%` }" />
        </div>
        <ul v-if="slip.payments.length" class="divide-y divide-dashed divide-ink/10 text-sm">
          <li v-for="p in slip.payments" :key="p.id" class="flex items-start justify-between gap-3 py-2">
            <div class="min-w-0">
              <p><span class="readout font-medium">{{ amount(p.amount) }}</span> <span class="text-ink/60">· {{ p.method_label }}</span></p>
              <p class="text-xs text-ink/50">{{ dateLabel(p.paid_on) }}<template v-if="p.reference"> · {{ p.reference }}</template><template v-if="p.transaction"> · bank line linked</template></p>
              <p v-if="p.note" class="text-xs text-ink/50">{{ p.note }}</p>
              <p class="text-[11px] text-ink/35">Logged by {{ p.created_by_name || 'someone' }}</p>
            </div>
            <button v-if="data.can_manage" type="button" class="btn-ghost btn-sm shrink-0" :disabled="busy" :aria-label="`Remove the ${amount(p.amount)} payment of ${dateLabel(p.paid_on)}`" @click="removePayment(p)">Remove</button>
          </li>
        </ul>
        <p v-else class="text-xs text-ink/50">Nothing paid yet.</p>

        <form v-if="canPay" class="grid gap-3 rounded-lg border border-ink/10 bg-panel/30 p-3" @submit.prevent="pay">
          <p class="text-sm font-medium">Record money paid to {{ name }}</p>
          <div class="grid grid-cols-2 gap-3">
            <label class="field"><span class="ledger-label">Amount (NPR)</span><input v-model="form.amount" type="number" step="0.01" min="0.01" :max="slip.balance" class="input readout" required /></label>
            <label class="field"><span class="ledger-label">Paid on</span><input v-model="form.paid_on" type="date" :max="todayNPT()" class="input" required /></label>
            <label class="field"><span class="ledger-label">How</span>
              <select v-model="form.method" class="input"><option v-for="m in PAYMENT_METHODS" :key="m.id" :value="m.id">{{ m.label }}</option></select>
            </label>
            <label class="field"><span class="ledger-label">Reference</span><input v-model="form.reference" maxlength="200" class="input" placeholder="Txn id, cheque no." /></label>
          </div>
          <label class="field"><span class="ledger-label">Note</span><input v-model="form.note" maxlength="500" class="input" placeholder="e.g. advance for Tihar" /></label>
          <p v-if="formError" class="text-sm text-rust" role="alert">{{ formError }}</p>
          <div class="flex items-center justify-between gap-2">
            <span class="text-xs text-ink/50">Pay part now and the rest later: the payslip is marked paid when the full {{ amount(slip.net) }} is in.</span>
            <button class="btn-ink btn-sm shrink-0" :disabled="busy">Record payment</button>
          </div>
        </form>
      </div>
    </div>
  </section>
</template>
