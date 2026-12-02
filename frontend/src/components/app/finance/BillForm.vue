<script setup lang="ts">
// Add or edit a bill. Staff (mode "mine") submit purchase bills made out to the company; finance records both kinds.
import { computed, reactive, ref, watch } from 'vue'
import api from '@/api/api'
import Modal from '../ui/Modal.vue'
import { errorMessage } from '../pm/pm'
import { amount, VAT_RATE, type Bill, type BillKind, type Lookup } from './finance'

const props = defineProps<{ open: boolean; bill?: Bill | null; mode: 'finance' | 'mine'; projects?: Lookup[] }>()
const emit = defineEmits<{ close: []; saved: [bill: Bill] }>()
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kathmandu' }).format(new Date())
const blank = () => ({ kind: 'purchase' as BillKind, bill_number: '', bill_date: today, party_name: '', party_pan: '', taxable_amount: '',
  vat_amount: '', exempt_amount: '', description: '', project: null as number | null, in_company_name: false })
const form = reactive(blank())
const vatTouched = ref(false)
const file = ref<File | null>(null)
const preview = ref('')
const error = ref('')
const saving = ref(false)

watch(() => props.open, (open) => {
  if (!open) return
  const b = props.bill
  Object.assign(form, blank(), b ? { kind: b.kind, bill_number: b.bill_number, bill_date: b.bill_date, party_name: b.party_name,
    party_pan: b.party_pan, taxable_amount: b.taxable_amount, vat_amount: b.vat_amount, exempt_amount: b.exempt_amount,
    description: b.description, project: b.project, in_company_name: b.in_company_name } : {})
  vatTouched.value = !!b
  setFile(null)
  error.value = ''
})
watch(() => form.taxable_amount, (v) => {
  if (!vatTouched.value) form.vat_amount = v ? (Math.round(Number(v) * VAT_RATE * 100) / 100).toFixed(2) : ''
})
const total = computed(() => Number(form.taxable_amount || 0) + Number(form.vat_amount || 0) + Number(form.exempt_amount || 0))
const needsFile = computed(() => props.mode === 'mine' && !props.bill)

function setFile(f: File | null) {
  if (preview.value) URL.revokeObjectURL(preview.value)
  file.value = f
  preview.value = f && f.type.startsWith('image/') ? URL.createObjectURL(f) : ''
}
function onFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0] ?? null
  if (f && f.size > 10 * 1024 * 1024) {
    error.value = 'The picture must be 10 MB or smaller.'
    return
  }
  error.value = ''
  setFile(f)
}

async function save() {
  if (needsFile.value && !file.value) {
    error.value = 'Take or attach a picture of the bill.'
    return
  }
  saving.value = true
  error.value = ''
  const data = new FormData()
  const fields: Record<string, unknown> = { ...form, exempt_amount: form.exempt_amount || '0' }
  if (props.mode === 'mine') delete fields.kind
  if (!vatTouched.value && !props.bill) delete fields.vat_amount  // let the server apply 13%
  for (const [k, v] of Object.entries(fields)) if (v !== null && v !== '') data.append(k, String(v))
  if (form.project === null && props.bill?.project) data.append('project', '')
  if (file.value) data.append('file', file.value)
  const base = props.mode === 'mine' ? 'finance/my-bills/' : 'finance/bills/'
  try {
    const { data: bill } = props.bill ? await api.patch<Bill>(`${base}${props.bill.id}/`, data) : await api.post<Bill>(base, data)
    emit('saved', bill)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal :open="open" :title="bill ? `Edit bill ${bill.bill_number}` : mode === 'mine' ? 'Submit a VAT bill' : 'Add a bill'" width="max-w-2xl" @close="emit('close')">
    <form class="grid gap-4" @submit.prevent="save">
      <p v-if="mode === 'mine'" class="rounded-lg border border-contour/40 bg-contour/10 px-3 py-2 text-sm text-contour-ink">
        Only bills made out to the company's name and PAN count. Photograph the whole bill so the number, date, PAN and amounts are readable.
      </p>
      <p v-if="bill?.status === 'rejected' && bill.review_note" class="rounded-lg border border-rust/30 bg-rust/5 px-3 py-2 text-sm text-rust">
        Finance asked for a fix: {{ bill.review_note }}
      </p>
      <div class="grid gap-4 sm:grid-cols-[1fr_200px]">
        <div class="grid content-start gap-3">
          <div v-if="mode === 'finance'" class="flex rounded-full border border-ink/15 p-0.5 self-start" role="radiogroup" aria-label="Bill type">
            <button v-for="k in (['purchase', 'sales'] as const)" :key="k" type="button" role="radio" :aria-checked="form.kind === k"
              class="rounded-full px-3 py-1 text-xs" :class="form.kind === k ? 'bg-ink text-paper' : 'text-ink/60'" @click="form.kind = k">
              {{ k === 'purchase' ? 'Purchase (we paid)' : 'Sales (we billed)' }}
            </button>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <label class="field"><span class="ledger-label">Bill number</span><input v-model="form.bill_number" class="input font-mono" required maxlength="60" /></label>
            <label class="field"><span class="ledger-label">Bill date</span><input v-model="form.bill_date" type="date" class="input" required /></label>
          </div>
          <div class="grid grid-cols-[1fr_140px] gap-3">
            <label class="field"><span class="ledger-label">{{ form.kind === 'sales' ? 'Customer' : 'Supplier' }}</span><input v-model="form.party_name" class="input" required maxlength="200" /></label>
            <label class="field"><span class="ledger-label">Their PAN / VAT no.</span><input v-model="form.party_pan" class="input font-mono" maxlength="20" inputmode="numeric" /></label>
          </div>
          <div class="grid grid-cols-3 gap-3">
            <label class="field"><span class="ledger-label">Taxable amount</span><input v-model="form.taxable_amount" type="number" step="0.01" min="0" class="input readout" /></label>
            <label class="field"><span class="ledger-label">VAT 13%</span><input v-model="form.vat_amount" type="number" step="0.01" min="0" class="input readout" @input="vatTouched = true" /></label>
            <label class="field"><span class="ledger-label">Non-taxable</span><input v-model="form.exempt_amount" type="number" step="0.01" min="0" class="input readout" placeholder="0" /></label>
          </div>
          <p class="text-right text-sm">Bill total <span class="readout font-medium">{{ amount(total) }}</span></p>
          <label class="field"><span class="ledger-label">What was it for</span><input v-model="form.description" class="input" maxlength="500" placeholder="e.g. Printer toner for the office" /></label>
          <label v-if="projects?.length" class="field"><span class="ledger-label">Project (optional)</span>
            <select v-model="form.project" class="input"><option :value="null">—</option><option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option></select>
          </label>
          <label class="flex items-start gap-2 text-sm">
            <input v-model="form.in_company_name" type="checkbox" class="mt-1 accent-ink" :required="mode === 'mine'" />
            <span>This bill is made out to the company's name and PAN.</span>
          </label>
        </div>
        <div class="grid content-start gap-2">
          <span class="ledger-label">Picture of the bill</span>
          <label class="grid aspect-[3/4] cursor-pointer place-items-center overflow-hidden rounded-lg border-2 border-dashed border-ink/20 bg-panel/40 text-center text-xs text-ink/55 hover:border-river/50">
            <img v-if="preview" :src="preview" alt="Selected bill" class="h-full w-full object-cover" />
            <span v-else-if="file" class="px-3">{{ file.name }}</span>
            <span v-else class="px-3">{{ bill?.has_file ? 'A picture is on file. Choose another to replace it.' : 'Take a photo or choose a file' }}<br />JPG, PNG, WebP or PDF · up to 10 MB</span>
            <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" class="sr-only" @change="onFile" />
          </label>
          <button v-if="file" type="button" class="text-xs text-ink/55 hover:text-rust" @click="setFile(null)">Remove</button>
        </div>
      </div>
      <p v-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
      <div class="flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="emit('close')">Cancel</button>
        <button class="btn-ink" :disabled="saving">{{ saving ? 'Saving…' : mode === 'mine' ? (bill ? 'Resubmit' : 'Submit bill') : 'Save bill' }}</button>
      </div>
    </form>
  </Modal>
</template>
