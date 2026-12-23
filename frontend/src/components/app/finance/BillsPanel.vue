<script setup lang="ts">
// Purchase and sales bills (the VAT registers), staff submissions to review, and the month-by-month VAT position.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import api from '@/api/api'
import StatusPill from '../ui/StatusPill.vue'
import { confirmDialog } from '../ui/confirm'
import { toast } from '../ui/toast'
import Modal from '../ui/Modal.vue'
import { errorMessage } from '../pm/pm'
import BillForm from './BillForm.vue'
import BillPicture from './BillPicture.vue'
import { amount, BILL_STATUS_LABEL, dateLabel, lookups, type Bill, type BillStatus, type VatRegister } from './finance'

const props = defineProps<{ fy: string }>()
const route = useRoute()
const kind = ref<'all' | 'purchase' | 'sales'>('all')
const status = ref<'all' | BillStatus>(['submitted', 'accepted', 'rejected'].includes(String(route.query.status)) ? (route.query.status as BillStatus) : 'all')
const search = ref('')
const bills = ref<Bill[]>([])
const register = ref<VatRegister | null>(null)
const loading = ref(true)
const showMonths = ref(false)

async function load() {
  loading.value = true
  try {
    const params = { fy: props.fy, kind: kind.value === 'all' ? undefined : kind.value, status: status.value === 'all' ? undefined : status.value }
    const [b, r] = await Promise.all([
      api.get<Bill[]>('finance/bills/', { params }),
      api.get<VatRegister>('finance/bills/register/', { params: { fy: props.fy } }),
    ])
    bills.value = b.data
    register.value = r.data
  } catch {
    toast.error('Could not load bills.')
  } finally {
    loading.value = false
  }
}
onMounted(load)
watch([kind, status, () => props.fy], load)

const shown = computed(() => {
  const q = search.value.trim().toLowerCase()
  return q ? bills.value.filter((b) => `${b.bill_number} ${b.party_name} ${b.party_pan} ${b.description}`.toLowerCase().includes(q)) : bills.value
})
const activeMonths = computed(() => register.value?.months.filter((m) => m.purchase.count || m.sales.count) ?? [])

const formOpen = ref(false)
const editing = ref<Bill | null>(null)
const viewing = ref<Bill | null>(null)
function add() {
  editing.value = null
  formOpen.value = true
}
function edit(b: Bill) {
  editing.value = b
  formOpen.value = true
}
function saved() {
  formOpen.value = false
  toast.success('Bill saved.')
  load()
}

async function accept(b: Bill) {
  try {
    await api.post(`finance/bills/${b.id}/accept/`, {})
    toast.success(`Bill ${b.bill_number} accepted.`)
    load()
  } catch (e) {
    toast.error(errorMessage(e))
  }
}
const rejecting = ref<Bill | null>(null)
const rejectNote = ref('')
const rejectError = ref('')
function startReject(b: Bill) {
  rejecting.value = b
  rejectNote.value = ''
  rejectError.value = ''
}
async function reject() {
  try {
    await api.post(`finance/bills/${rejecting.value!.id}/reject/`, { note: rejectNote.value })
    rejecting.value = null
    load()
  } catch (e) {
    rejectError.value = errorMessage(e)
  }
}
async function remove(b: Bill) {
  if (!(await confirmDialog({ title: `Delete bill ${b.bill_number}?`, body: 'Its picture is deleted too.', confirmLabel: 'Delete', danger: true }))) return
  try {
    await api.delete(`finance/bills/${b.id}/`)
    load()
  } catch (e) {
    toast.error(errorMessage(e))
  }
}
const TONE: Record<BillStatus, string> = { submitted: 'submitted', accepted: 'approved', rejected: 'rejected' }
</script>

<template>
  <div class="grid grid-cols-1 gap-6">
    <section v-if="register" aria-labelledby="vat-title">
      <div class="mb-3 flex flex-wrap items-end gap-3">
        <div>
          <h2 id="vat-title" class="text-lg font-semibold">VAT position · FY {{ fy }}</h2>
          <p class="text-sm text-ink/70">From accepted bills. File the VAT return by the 25th of the next Nepali month.</p>
        </div>
        <span class="flex-1" />
        <button type="button" class="btn-ghost btn-sm" :aria-expanded="showMonths" :disabled="!activeMonths.length" @click="showMonths = !showMonths">
          {{ showMonths ? 'Hide months' : 'By month' }}
        </button>
      </div>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div class="panel p-4">
          <p class="ledger-label">Sales VAT collected</p>
          <p class="readout mt-2 text-xl">{{ amount(register.totals.sales.vat) }}</p>
          <p class="mt-1 text-xs text-ink/65">{{ register.totals.sales.count }} sales bills · taxable {{ amount(register.totals.sales.taxable, 0) }}</p>
        </div>
        <div class="panel p-4">
          <p class="ledger-label">Purchase VAT to claim</p>
          <p class="readout mt-2 text-xl">{{ amount(register.totals.purchase.vat) }}</p>
          <p class="mt-1 text-xs text-ink/65">{{ register.totals.purchase.count }} purchase bills · taxable {{ amount(register.totals.purchase.taxable, 0) }}</p>
        </div>
        <div class="panel p-4">
          <p class="ledger-label">{{ Number(register.totals.vat_payable) >= 0 ? 'Net VAT payable' : 'VAT credit carried' }}</p>
          <p class="readout mt-2 text-xl" :class="Number(register.totals.vat_payable) > 0 ? 'text-rust' : 'text-moss'">{{ amount(Math.abs(Number(register.totals.vat_payable))) }}</p>
          <p class="mt-1 text-xs text-ink/65">Sales VAT minus purchase VAT</p>
        </div>
      </div>
      <div v-if="showMonths" class="panel relative mt-3 overflow-x-auto">
        <table class="ledger-table text-[13px]">
          <thead><tr><th>Month</th><th class="text-right">Sales taxable</th><th class="text-right">Sales VAT</th><th class="text-right">Purchase taxable</th><th class="text-right">Purchase VAT</th><th class="text-right">Payable</th></tr></thead>
          <tbody>
            <tr v-for="m in activeMonths" :key="m.label">
              <td>{{ m.label }}</td>
              <td class="readout text-right">{{ amount(m.sales.taxable) }}</td><td class="readout text-right">{{ amount(m.sales.vat) }}</td>
              <td class="readout text-right">{{ amount(m.purchase.taxable) }}</td><td class="readout text-right">{{ amount(m.purchase.vat) }}</td>
              <td class="readout text-right font-medium" :class="Number(m.vat_payable) > 0 ? 'text-rust' : 'text-moss'">{{ amount(m.vat_payable) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section aria-labelledby="bills-title">
      <div class="mb-3 flex flex-wrap items-end gap-3">
        <h2 id="bills-title" class="text-lg font-semibold">Bills</h2>
        <span v-if="register?.awaiting_review" class="rounded-full bg-contour/15 px-2 py-0.5 text-xs text-contour-ink">{{ register.awaiting_review }} awaiting review</span>
        <span class="flex-1" />
        <label class="field"><span class="ledger-label">Type</span>
          <select v-model="kind" class="input w-auto"><option value="all">All</option><option value="purchase">Purchase</option><option value="sales">Sales</option></select></label>
        <label class="field"><span class="ledger-label">Status</span>
          <select v-model="status" class="input w-auto"><option value="all">All</option><option v-for="(l, s) in BILL_STATUS_LABEL" :key="s" :value="s">{{ l }}</option></select></label>
        <label class="field"><span class="ledger-label">Search</span><input v-model="search" type="search" class="input w-48" placeholder="Number, party, PAN" /></label>
        <button class="btn-ink" @click="add">Add bill</button>
      </div>
      <div class="panel relative overflow-x-auto" :aria-busy="loading">
        <table class="ledger-table text-[13px]">
          <thead>
            <tr><th>Bill</th><th>Party</th><th class="text-right">Taxable</th><th class="text-right">VAT</th><th class="text-right">Total</th><th>From</th><th>Status</th><th><span class="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="b in shown" :key="b.id">
              <td class="whitespace-nowrap">
                <button type="button" class="flex items-center gap-2 text-left hover:text-river" :disabled="!b.has_file" :title="b.has_file ? 'View picture' : 'No picture'" @click="viewing = b">
                  <span class="rounded px-1.5 py-0.5 text-xs" :class="b.kind === 'sales' ? 'bg-moss/12 text-moss' : 'bg-river/12 text-river'">{{ b.kind === 'sales' ? 'SALE' : 'BUY' }}</span>
                  <span><span class="block font-medium text-ink">{{ b.bill_number }}</span><span class="block text-xs text-ink/65">{{ dateLabel(b.bill_date) }}</span></span>
                  <svg v-if="b.has_file" viewBox="0 0 24 24" class="h-3.5 w-3.5 text-ink/65" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="9" cy="11" r="2" /><path d="m21 17-5-5-8 8" /></svg>
                </button>
              </td>
              <td class="min-w-40">
                <span class="block text-ink">{{ b.party_name }}</span>
                <span class="block text-xs text-ink/65">{{ b.party_pan ? `PAN ${b.party_pan}` : 'No PAN' }}{{ b.description ? ` · ${b.description}` : '' }}</span>
              </td>
              <td class="readout text-right">{{ amount(b.taxable_amount) }}</td>
              <td class="readout text-right">{{ amount(b.vat_amount) }}</td>
              <td class="readout text-right font-medium text-ink">{{ amount(b.total) }}</td>
              <td class="text-xs text-ink/70">{{ b.submitted_by_name || 'Finance' }}<span v-if="!b.in_company_name" class="block text-rust">Not in company name</span></td>
              <td>
                <StatusPill :status="TONE[b.status]" :label="BILL_STATUS_LABEL[b.status]" />
                <span v-if="b.status === 'rejected' && b.review_note" class="mt-1 block max-w-48 text-xs text-ink/65">{{ b.review_note }}</span>
              </td>
              <td><div class="flex justify-end gap-2 whitespace-nowrap">
                <template v-if="b.status === 'submitted'">
                  <button class="btn-ink btn-sm" @click="accept(b)">Accept</button>
                  <button class="btn-ghost btn-sm" @click="startReject(b)">Reject</button>
                </template>
                <button class="btn-ghost btn-sm" @click="edit(b)">Edit</button>
                <button class="btn-ghost btn-sm text-rust" @click="remove(b)">Delete</button>
              </div></td>
            </tr>
            <tr v-if="!loading && !shown.length"><td colspan="8" class="py-8 text-center text-ink/70">No bills{{ status !== 'all' || kind !== 'all' || search ? ' match these filters' : ` in FY ${fy} yet. Add one, or ask staff to submit theirs from My pay, under VAT bills` }}.</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <BillForm :open="formOpen" :bill="editing" mode="finance" :projects="lookups.projects" @close="formOpen = false" @saved="saved" />
    <BillPicture :bill="viewing" base="finance/bills" @close="viewing = null" />
    <Modal :open="!!rejecting" :title="rejecting ? `Reject bill ${rejecting.bill_number}` : ''" @close="rejecting = null">
      <form class="grid gap-3" @submit.prevent="reject">
        <label class="field"><span class="ledger-label">What needs fixing</span>
          <textarea v-model="rejectNote" class="input" rows="3" required maxlength="2000" placeholder="e.g. The bill is in a personal name, not the company's." /></label>
        <p v-if="rejectError" role="alert" class="text-sm text-rust">{{ rejectError }}</p>
        <button class="btn-danger justify-self-end">Reject and tell them</button>
      </form>
    </Modal>
  </div>
</template>
