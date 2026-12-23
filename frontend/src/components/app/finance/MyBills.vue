<script setup lang="ts">
// "I have a VAT bill in the company's name": photograph it, submit it, fix and resubmit if finance sends it back.
import { nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import api from '@/api/api'
import StatusPill from '../ui/StatusPill.vue'
import { confirmDialog } from '../ui/confirm'
import { toast } from '../ui/toast'
import { errorMessage } from '../pm/pm'
import BillForm from './BillForm.vue'
import BillPicture from './BillPicture.vue'
import { amount, BILL_STATUS_LABEL, dateLabel, type Bill, type BillStatus } from './finance'

const route = useRoute()
const bills = ref<Bill[]>([])
const section = ref<HTMLElement | null>(null)
const formOpen = ref(false)
const editing = ref<Bill | null>(null)
const viewing = ref<Bill | null>(null)
const TONE: Record<BillStatus, string> = { submitted: 'submitted', accepted: 'approved', rejected: 'rejected' }

async function load() {
  bills.value = (await api.get<Bill[]>('finance/my-bills/')).data
}
onMounted(async () => {
  await load().catch(() => toast.error('Could not load your bills.'))
  if (route.query.tab === 'bills') {
    await nextTick()
    section.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
})
function open(b: Bill | null) {
  editing.value = b
  formOpen.value = true
}
function saved(b: Bill) {
  formOpen.value = false
  toast.success(editing.value ? `Bill ${b.bill_number} resubmitted.` : `Bill ${b.bill_number} sent to finance.`)
  load()
}
async function remove(b: Bill) {
  if (!(await confirmDialog({ title: `Withdraw bill ${b.bill_number}?`, body: 'Finance will no longer see it.', confirmLabel: 'Withdraw', danger: true }))) return
  try {
    await api.delete(`finance/my-bills/${b.id}/`)
    load()
  } catch (e) {
    toast.error(errorMessage(e))
  }
}
</script>

<template>
  <section ref="section" id="bills" aria-labelledby="mybills-title" class="scroll-mt-6">
    <div class="mb-3 flex flex-wrap items-end gap-3">
      <div>
        <h2 id="mybills-title" class="text-lg font-semibold">VAT bills</h2>
        <p class="text-sm text-ink/70">Bought something with a VAT bill in the company's name? Send a photo so finance can claim the VAT.</p>
      </div>
      <span class="flex-1" />
      <button class="btn-ink" @click="open(null)">Submit a VAT bill</button>
    </div>
    <p v-if="!bills.length" class="panel p-5 text-sm text-ink/70">You haven't submitted any bills yet.</p>
    <ul v-else class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
      <li v-for="b in bills" :key="b.id" class="panel flex flex-col p-4">
        <div class="flex items-start gap-2">
          <div class="min-w-0 flex-1">
            <p class="truncate font-medium text-ink">{{ b.party_name }}</p>
            <p class="text-xs text-ink/65">#{{ b.bill_number }} · {{ dateLabel(b.bill_date) }}</p>
          </div>
          <StatusPill :status="TONE[b.status]" :label="BILL_STATUS_LABEL[b.status]" />
        </div>
        <p class="readout mt-3 text-lg">{{ amount(b.total) }} <span class="text-xs text-ink/65">incl. VAT {{ amount(b.vat_amount) }}</span></p>
        <p v-if="b.description" class="mt-1 text-sm text-ink/70">{{ b.description }}</p>
        <p v-if="b.status === 'rejected' && b.review_note" class="mt-2 rounded-md bg-rust/5 px-2.5 py-1.5 text-xs text-rust">{{ b.review_note }}</p>
        <div class="mt-auto flex flex-wrap gap-2 pt-3 text-xs">
          <button v-if="b.has_file" class="hover:text-river" @click="viewing = b">View picture</button>
          <button v-if="b.status !== 'accepted'" class="hover:text-river" @click="open(b)">{{ b.status === 'rejected' ? 'Fix and resubmit' : 'Edit' }}</button>
          <button v-if="b.status !== 'accepted'" class="ml-auto text-rust" @click="remove(b)">Withdraw</button>
        </div>
      </li>
    </ul>
    <BillForm :open="formOpen" :bill="editing" mode="mine" @close="formOpen = false" @saved="saved" />
    <BillPicture :bill="viewing" base="finance/my-bills" @close="viewing = null" />
  </section>
</template>
