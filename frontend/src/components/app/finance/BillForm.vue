<script setup lang="ts">
// Add or edit a bill. Staff (mode "mine") submit purchase bills made out to the company; finance records both kinds.
// A new bill starts with its picture: Claude reads it (`…/read/`) and the form shows a short summary to check.
// The full fields only open on "Edit details", when something couldn't be read, or when editing a saved bill.
import { computed, reactive, ref, watch } from 'vue'
import api from '@/api/api'
import Modal from '../ui/Modal.vue'
import { errorMessage } from '../pm/pm'
import { amount, dateLabel, VAT_RATE, type Bill, type BillKind, type Lookup } from './finance'

const props = defineProps<{ open: boolean; bill?: Bill | null; mode: 'finance' | 'mine'; projects?: Lookup[] }>()
const emit = defineEmits<{ close: []; saved: [bill: Bill] }>()
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kathmandu' }).format(new Date())
const blank = () => ({ kind: 'purchase' as BillKind, bill_number: '', bill_date: today, party_name: '', party_pan: '', taxable_amount: '',
  vat_amount: '', exempt_amount: '', description: '', project: null as number | null, in_company_name: false })
type Fields = ReturnType<typeof blank>
type Reading = { found: boolean; fields: Partial<Fields>; error: string }

const form = reactive(blank())
const vatTouched = ref(false)
const file = ref<File | null>(null)
const preview = ref('')
const error = ref('')
const saving = ref(false)
// pick = waiting for the picture · reading = Claude at work · review = summary · edit = every field
const step = ref<'pick' | 'reading' | 'review' | 'edit'>('pick')
const notice = ref('')
let readSeq = 0

watch(() => props.open, (open) => {
  if (!open) return
  const b = props.bill
  Object.assign(form, blank(), b ? { kind: b.kind, bill_number: b.bill_number, bill_date: b.bill_date, party_name: b.party_name,
    party_pan: b.party_pan, taxable_amount: b.taxable_amount, vat_amount: b.vat_amount, exempt_amount: b.exempt_amount,
    description: b.description, project: b.project, in_company_name: b.in_company_name } : {})
  vatTouched.value = !!b
  setFile(null)
  error.value = ''
  notice.value = ''
  step.value = b ? 'edit' : 'pick'
  readSeq++
})
watch(() => form.taxable_amount, (v) => {
  if (!vatTouched.value) form.vat_amount = v ? (Math.round(Number(v) * VAT_RATE * 100) / 100).toFixed(2) : ''
})
const total = computed(() => Number(form.taxable_amount || 0) + Number(form.vat_amount || 0) + Number(form.exempt_amount || 0))
const needsFile = computed(() => props.mode === 'mine' && !props.bill)
const missing = computed(() => {
  const out: string[] = []
  if (!form.bill_number.trim()) out.push('bill number')
  if (!form.bill_date) out.push('date')
  if (!form.party_name.trim()) out.push(form.kind === 'sales' ? 'customer' : 'supplier')
  if (!Number(form.taxable_amount) && !Number(form.exempt_amount)) out.push('amount')
  return out
})
const partyLabel = computed(() => (form.kind === 'sales' ? 'Customer' : 'Supplier'))

function setFile(f: File | null) {
  if (preview.value) URL.revokeObjectURL(preview.value)
  file.value = f
  preview.value = f && f.type.startsWith('image/') ? URL.createObjectURL(f) : ''
}
function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0] ?? null
  input.value = ''
  if (f && f.size > 10 * 1024 * 1024) {
    error.value = 'The picture must be 10 MB or smaller.'
    return
  }
  error.value = ''
  setFile(f)
  if (f && !props.bill) read(f)
}

async function read(f: File) {
  const seq = ++readSeq
  step.value = 'reading'
  notice.value = ''
  const data = new FormData()
  data.append('file', f)
  const base = props.mode === 'mine' ? 'finance/my-bills/' : 'finance/bills/'
  try {
    const { data: r } = await api.post<Reading>(`${base}read/`, data)
    if (seq !== readSeq) return
    if (r.found) {
      vatTouched.value = true  // keep the VAT printed on the bill
      Object.assign(form, blank(), r.fields)
      if (!form.bill_date) form.bill_date = today
      step.value = missing.value.length ? 'edit' : 'review'
      if (missing.value.length) notice.value = `Couldn't read the ${missing.value.join(', ')}. Fill ${missing.value.length > 1 ? 'them' : 'it'} in below.`
    } else {
      step.value = 'edit'
      notice.value = r.error || "Couldn't read this bill. Fill in the details below."
    }
  } catch (e) {
    if (seq !== readSeq) return
    step.value = 'edit'
    notice.value = `${errorMessage(e)} Fill in the details below.`
  }
}
function retry() {
  if (file.value) read(file.value)
}
function removeFile() {
  setFile(null)
  readSeq++
  if (!props.bill) {
    Object.assign(form, blank())
    vatTouched.value = false
    notice.value = ''
    step.value = 'pick'
  }
}

async function save() {
  if (needsFile.value && !file.value) {
    error.value = 'Take or attach a picture of the bill.'
    return
  }
  if (missing.value.length) {
    step.value = 'edit'
    error.value = `Add the ${missing.value.join(', ')}.`
    return
  }
  if (props.mode === 'mine' && !form.in_company_name) {
    error.value = "Only bills made out to the company's name and PAN can be submitted."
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
    step.value = 'edit'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal :open="open" :title="bill ? `Edit bill ${bill.bill_number}` : mode === 'mine' ? 'Submit a VAT bill' : 'Add a bill'" width="max-w-2xl" @close="emit('close')">
    <!-- 1. Just the picture -->
    <div v-if="step === 'pick'" class="grid gap-3">
      <label class="grid min-h-64 cursor-pointer place-items-center rounded-xl border-2 border-dashed border-ink/20 bg-panel/40 p-6 text-center hover:border-river/50">
        <span class="grid justify-items-center gap-2">
          <svg aria-hidden="true" viewBox="0 0 24 24" class="h-9 w-9 text-ink/40" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M3 8.5A2.5 2.5 0 0 1 5.5 6h1.6l1.2-1.8A1.5 1.5 0 0 1 9.5 3.5h5a1.5 1.5 0 0 1 1.2.7L16.9 6h1.6A2.5 2.5 0 0 1 21 8.5v9a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z" /><circle cx="12" cy="12.5" r="3.5" /></svg>
          <span class="font-medium">Take a photo of the bill</span>
          <span class="text-sm text-ink/55">or choose a file. Claude reads it and fills in the details for you.</span>
          <span class="text-xs text-ink/40">JPG, PNG, WebP or PDF · up to 10 MB</span>
        </span>
        <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" class="sr-only" @change="onFile" />
      </label>
      <p v-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
      <div class="flex items-center justify-between gap-2">
        <button v-if="mode === 'finance'" type="button" class="text-sm text-ink/55 underline-offset-2 hover:underline" @click="step = 'edit'">Enter it by hand</button>
        <span v-else />
        <button type="button" class="btn-ghost" @click="emit('close')">Cancel</button>
      </div>
    </div>

    <form v-else class="grid gap-4" @submit.prevent="save">
      <p v-if="bill?.status === 'rejected' && bill.review_note" class="rounded-lg border border-rust/30 bg-rust/5 px-3 py-2 text-sm text-rust">
        Finance asked for a fix: {{ bill.review_note }}
      </p>
      <p v-if="notice" class="flex flex-wrap items-center gap-x-3 rounded-lg border border-contour/40 bg-contour/10 px-3 py-2 text-sm text-contour-ink">
        {{ notice }}
        <button v-if="file && !bill" type="button" class="underline underline-offset-2" @click="retry">Try again</button>
      </p>
      <div class="grid gap-4 sm:grid-cols-[1fr_180px]">
        <!-- 2. Claude at work -->
        <div v-if="step === 'reading'" class="grid min-h-48 place-items-center text-center" role="status" aria-live="polite">
          <span class="grid justify-items-center gap-3">
            <span class="h-6 w-6 animate-spin rounded-full border-2 border-ink/15 border-t-river" aria-hidden="true" />
            <span class="font-medium">Reading the bill…</span>
            <span class="text-sm text-ink/55">This takes a few seconds.</span>
          </span>
        </div>

        <!-- 3. What Claude read, to check -->
        <div v-else-if="step === 'review'" class="grid content-start gap-4">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <p class="ledger-label">{{ partyLabel }}</p>
              <p class="truncate text-lg font-medium">{{ form.party_name }}</p>
              <p class="text-sm text-ink/55"><span v-if="form.party_pan" class="font-mono">PAN {{ form.party_pan }} · </span>Bill <span class="font-mono">{{ form.bill_number }}</span> · {{ dateLabel(form.bill_date) }}</p>
            </div>
            <span v-if="mode === 'finance'" class="shrink-0 rounded-full border border-ink/15 px-2.5 py-0.5 text-xs text-ink/60">{{ form.kind === 'sales' ? 'Sales' : 'Purchase' }}</span>
          </div>
          <dl class="grid gap-1 text-sm">
            <div v-if="Number(form.taxable_amount)" class="flex justify-between"><dt class="text-ink/55">Taxable</dt><dd class="readout">{{ amount(form.taxable_amount) }}</dd></div>
            <div v-if="Number(form.taxable_amount)" class="flex justify-between"><dt class="text-ink/55">VAT</dt><dd class="readout">{{ amount(form.vat_amount) }}</dd></div>
            <div v-if="Number(form.exempt_amount)" class="flex justify-between"><dt class="text-ink/55">Non-taxable</dt><dd class="readout">{{ amount(form.exempt_amount) }}</dd></div>
            <div class="mt-1 flex justify-between border-t border-ink/10 pt-1.5 font-medium"><dt>Total</dt><dd class="readout">{{ amount(total) }}</dd></div>
          </dl>
          <p v-if="form.description" class="text-sm"><span class="text-ink/55">For </span>{{ form.description }}</p>
          <p v-if="form.in_company_name" class="text-sm text-moss">✓ Made out to the company</p>
          <label v-else class="flex items-start gap-2 rounded-lg border border-rust/30 bg-rust/5 px-3 py-2 text-sm">
            <input v-model="form.in_company_name" type="checkbox" class="mt-1 accent-ink" />
            <span>This bill doesn't seem to be in the company's name{{ mode === 'mine' ? ", so it can't be submitted" : '' }}. Tick if it is.</span>
          </label>
          <label v-if="projects?.length" class="field"><span class="ledger-label">Project (optional)</span>
            <select v-model="form.project" class="input"><option :value="null">—</option><option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option></select>
          </label>
          <button type="button" class="justify-self-start text-sm text-ink/55 underline underline-offset-2 hover:text-ink" @click="step = 'edit'">Something wrong? Edit details</button>
        </div>

        <!-- 4. Every field -->
        <div v-else class="grid content-start gap-3">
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
            <label class="field"><span class="ledger-label">{{ partyLabel }}</span><input v-model="form.party_name" class="input" required maxlength="200" /></label>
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
          <label class="grid aspect-[3/4] cursor-pointer place-items-center overflow-hidden rounded-lg border-2 border-dashed border-ink/20 bg-panel/40 text-center text-xs text-ink/55 hover:border-river/50"
            :class="{ 'pointer-events-none opacity-70': step === 'reading' }">
            <img v-if="preview" :src="preview" alt="Selected bill" class="h-full w-full object-cover" />
            <span v-else-if="file" class="px-3">{{ file.name }}</span>
            <span v-else class="px-3">{{ bill?.has_file ? 'A picture is on file. Choose another to replace it.' : 'Take a photo or choose a file' }}<br />JPG, PNG, WebP or PDF · up to 10 MB</span>
            <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" class="sr-only" :disabled="step === 'reading'" @change="onFile" />
          </label>
          <button v-if="file && step !== 'reading'" type="button" class="text-xs text-ink/55 hover:text-rust" @click="removeFile">{{ bill ? 'Remove' : 'Use another picture' }}</button>
        </div>
      </div>
      <p v-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
      <div class="flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="emit('close')">Cancel</button>
        <button class="btn-ink" :disabled="saving || step === 'reading'">{{ saving ? 'Saving…' : mode === 'mine' ? (bill ? 'Resubmit' : 'Submit bill') : 'Save bill' }}</button>
      </div>
    </form>
  </Modal>
</template>
