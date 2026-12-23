<script setup lang="ts">
// Ask HR for something: a monitor, a desk, drinking water, stationery. Follow it until it's fulfilled.
import { onMounted, reactive, ref } from 'vue'
import api from '@/api/api'
import Modal from '../ui/Modal.vue'
import StatusPill from '../ui/StatusPill.vue'
import { toast } from '../ui/toast'
import { errorMessage } from '../pm/pm'
import { COMMON_REQUESTS, REQUEST_STATUS_LABEL, REQUEST_TONE, timestamp, URGENCY_LABEL, type ResourceRequest, type Urgency } from './inventory'

const rows = ref<ResourceRequest[]>([])
const open = ref(false)
const busy = ref(false)
const error = ref('')
const form = reactive({ item: '', quantity: 1, reason: '', urgency: 'normal' as Urgency })

async function load() {
  rows.value = (await api.get<ResourceRequest[]>('inventory/my-requests/')).data
}
onMounted(() => load().catch(() => {}))
function start(item = '') {
  Object.assign(form, { item, quantity: 1, reason: '', urgency: 'normal' })
  error.value = ''
  open.value = true
}
async function send() {
  busy.value = true
  error.value = ''
  try {
    await api.post('inventory/my-requests/', form)
    open.value = false
    toast.success(`Asked HR for ${form.item}.`)
    load()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
async function cancel(r: ResourceRequest) {
  try {
    await api.post(`inventory/my-requests/${r.id}/cancel/`)
    load()
  } catch (e) {
    toast.error(errorMessage(e))
  }
}
</script>

<template>
  <section aria-labelledby="myreq-heading">
    <div class="mb-3 flex flex-wrap items-center gap-3">
      <h2 id="myreq-heading" class="ledger-label">Requests</h2>
      <span class="flex-1" />
      <button class="btn-ink btn-sm" @click="start()">Request something</button>
    </div>
    <div v-if="!rows.length" class="panel p-5">
      <p class="text-sm text-ink/70">Need equipment or supplies? Ask HR here and follow it until it arrives.</p>
      <div class="mt-3 flex flex-wrap gap-1.5">
        <button v-for="c in COMMON_REQUESTS" :key="c" type="button" class="rounded-full border border-ink/15 px-2.5 py-0.5 text-xs hover:border-river/50 hover:bg-panel" @click="start(c)">{{ c }}</button>
      </div>
    </div>
    <ul v-else class="grid gap-2">
      <li v-for="r in rows" :key="r.id" class="panel flex flex-wrap items-center gap-3 px-4 py-3">
        <div class="min-w-0 flex-1">
          <p class="font-medium text-ink">{{ r.quantity > 1 ? `${r.quantity} × ` : '' }}{{ r.item }}
            <span v-if="r.urgency === 'high'" class="ml-1 rounded-full bg-rust/10 px-1.5 py-px text-xs font-normal text-rust">Urgent</span></p>
          <p class="text-xs text-ink/65">Asked {{ timestamp(r.created_at) }}<template v-if="r.decided_by_name"> · {{ r.decided_by_name }}</template></p>
          <p v-if="r.decision_note" class="mt-1 text-sm text-ink/70">{{ r.decision_note }}</p>
          <p v-if="r.asset" class="mt-1 text-xs text-moss">{{ r.asset.name }} ({{ r.asset.tag }}) is assigned to you.</p>
        </div>
        <StatusPill :status="REQUEST_TONE[r.status]" :label="REQUEST_STATUS_LABEL[r.status]" />
        <button v-if="r.status === 'pending' || r.status === 'approved'" type="button" class="text-xs text-ink/65 hover:text-rust" @click="cancel(r)">Cancel</button>
      </li>
    </ul>

    <Modal :open="open" title="Request something" @close="open = false">
      <form class="grid grid-cols-1 gap-4" @submit.prevent="send">
        <label class="field"><span class="ledger-label">What do you need?</span>
          <input v-model="form.item" class="input" list="req-common" required maxlength="200" placeholder="e.g. A second monitor" />
          <datalist id="req-common"><option v-for="c in COMMON_REQUESTS" :key="c" :value="c" /></datalist>
        </label>
        <div class="grid grid-cols-2 gap-3">
          <label class="field"><span class="ledger-label">How many</span><input v-model.number="form.quantity" type="number" min="1" max="100" class="input" required /></label>
          <label class="field"><span class="ledger-label">How soon</span>
            <select v-model="form.urgency" class="input"><option v-for="(l, u) in URGENCY_LABEL" :key="u" :value="u">{{ l }}</option></select></label>
        </div>
        <label class="field"><span class="ledger-label">Why (helps HR decide)</span><textarea v-model="form.reason" class="input" rows="3" maxlength="2000" placeholder="e.g. My screen flickers and I review drawings all day." /></label>
        <p v-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
        <button class="btn-ink justify-self-end" :disabled="busy || !form.item.trim()">{{ busy ? 'Sending…' : 'Send to HR' }}</button>
      </form>
    </Modal>
  </section>
</template>
