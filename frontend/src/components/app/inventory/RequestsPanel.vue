<script setup lang="ts">
// HR's queue of staff requests (monitor, desk, water…): approve, decline with a reason, or fulfil, optionally
// by handing over an available asset, which records the assignment like any other handover.
import { computed, onMounted, ref, watch } from 'vue'
import api from '@/api/api'
import Modal from '../ui/Modal.vue'
import StatusPill from '../ui/StatusPill.vue'
import { toast } from '../ui/toast'
import { errorMessage } from '../pm/pm'
import { REQUEST_STATUS_LABEL, REQUEST_TONE, timestamp, URGENCY_LABEL, type Asset, type RequestStatus, type ResourceRequest } from './inventory'

const emit = defineEmits<{ changed: [] }>()
const filter = ref<'open' | RequestStatus | 'all'>('open')
const rows = ref<ResourceRequest[]>([])
const loading = ref(true)

async function load() {
  loading.value = true
  try {
    const params = filter.value === 'open' ? { open: 1 } : filter.value === 'all' ? {} : { status: filter.value }
    rows.value = (await api.get<ResourceRequest[]>('inventory/requests/', { params })).data
  } catch {
    toast.error('Could not load requests.')
  } finally {
    loading.value = false
  }
}
onMounted(load)
watch(filter, load)
const urgentFirst = computed(() => [...rows.value].sort((a, b) => Number(b.urgency === 'high') - Number(a.urgency === 'high')))

async function approve(r: ResourceRequest) {
  try {
    await api.post(`inventory/requests/${r.id}/approve/`, {})
    toast.success(`Approved ${r.item} for ${r.requester_name}.`)
    load()
  } catch (e) {
    toast.error(errorMessage(e))
  }
}

// one dialog for reject and fulfil
const acting = ref<{ r: ResourceRequest; mode: 'reject' | 'fulfil' } | null>(null)
const note = ref('')
const asset = ref<number | null>(null)
const dueBack = ref('')
const available = ref<Asset[]>([])
const error = ref('')
async function start(r: ResourceRequest, mode: 'reject' | 'fulfil') {
  acting.value = { r, mode }
  note.value = ''
  asset.value = null
  dueBack.value = ''
  error.value = ''
  if (mode === 'fulfil') {
    const { data } = await api.get<Asset[]>('inventory/assets/', { params: { status: 'available' } }).catch(() => ({ data: [] as Asset[] }))
    available.value = data
  }
}
async function finish() {
  const { r, mode } = acting.value!
  try {
    const body = mode === 'fulfil' ? { note: note.value, asset: asset.value, due_back: dueBack.value || null } : { note: note.value }
    await api.post(`inventory/requests/${r.id}/${mode}/`, body)
    toast.success(mode === 'fulfil' ? `${r.requester_name} was told their ${r.item} is ready.` : 'Request declined.')
    acting.value = null
    load()
    emit('changed')
  } catch (e) {
    error.value = errorMessage(e)
  }
}
</script>

<template>
  <section aria-labelledby="req-title">
    <div class="mb-3 flex flex-wrap items-end gap-3">
      <div>
        <h2 id="req-title" class="text-lg font-medium">Requests from staff</h2>
        <p class="text-sm text-ink/60">Equipment, furniture and supplies people asked for. Urgent ones are listed first.</p>
      </div>
      <span class="flex-1" />
      <label class="field"><span class="ledger-label">Show</span>
        <select v-model="filter" class="input w-auto">
          <option value="open">Open (pending + approved)</option>
          <option v-for="(l, s) in REQUEST_STATUS_LABEL" :key="s" :value="s">{{ l }}</option>
          <option value="all">All</option>
        </select>
      </label>
    </div>
    <div class="panel relative overflow-x-auto" :aria-busy="loading">
      <table class="ledger-table text-[13px]">
        <thead><tr><th>Request</th><th>From</th><th>Asked</th><th>Status</th><th><span class="sr-only">Actions</span></th></tr></thead>
        <tbody>
          <tr v-for="r in urgentFirst" :key="r.id">
            <td class="min-w-56">
              <span class="block font-medium text-ink">{{ r.quantity > 1 ? `${r.quantity} × ` : '' }}{{ r.item }}
                <span v-if="r.urgency === 'high'" class="ml-1 rounded-full bg-rust/10 px-1.5 py-px text-[10px] font-normal text-rust">Urgent</span></span>
              <span v-if="r.reason" class="block text-xs text-ink/60">{{ r.reason }}</span>
              <span v-if="r.asset" class="block text-xs text-moss">Handed over {{ r.asset.tag }} · {{ r.asset.name }}</span>
            </td>
            <td>{{ r.requester_name }}<span v-if="r.requester_department" class="block text-xs text-ink/55">{{ r.requester_department }}</span></td>
            <td class="whitespace-nowrap text-xs text-ink/60">{{ timestamp(r.created_at) }}<span v-if="r.urgency === 'low'" class="block">{{ URGENCY_LABEL.low }}</span></td>
            <td>
              <StatusPill :status="REQUEST_TONE[r.status]" :label="REQUEST_STATUS_LABEL[r.status]" />
              <span v-if="r.decision_note" class="mt-1 block max-w-48 text-[11px] text-ink/55">{{ r.decision_note }}</span>
            </td>
            <td><div class="flex justify-end gap-2 whitespace-nowrap">
              <button v-if="r.status === 'pending'" class="btn-ghost btn-sm" @click="approve(r)">Approve</button>
              <button v-if="r.status === 'pending' || r.status === 'approved'" class="btn-ink btn-sm" @click="start(r, 'fulfil')">Fulfil</button>
              <button v-if="r.status === 'pending' || r.status === 'approved'" class="btn-ghost btn-sm text-rust" @click="start(r, 'reject')">Decline</button>
            </div></td>
          </tr>
          <tr v-if="!loading && !rows.length"><td colspan="5" class="py-8 text-center text-ink/60">{{ filter === 'open' ? 'No open requests. Nothing is waiting on you.' : 'No requests in this view.' }}</td></tr>
        </tbody>
      </table>
    </div>

    <Modal :open="!!acting" :title="acting ? `${acting.mode === 'fulfil' ? 'Fulfil' : 'Decline'}: ${acting.r.item} for ${acting.r.requester_name}` : ''" @close="acting = null">
      <form v-if="acting" class="grid gap-3" @submit.prevent="finish">
        <template v-if="acting.mode === 'fulfil'">
          <label class="field"><span class="ledger-label">Hand over an asset (optional)</span>
            <select v-model="asset" class="input">
              <option :value="null">No asset: a consumable or bought for them</option>
              <option v-for="a in available" :key="a.id" :value="a.id">{{ a.tag }} · {{ a.name }} ({{ a.category_name }})</option>
            </select>
          </label>
          <label v-if="asset" class="field"><span class="ledger-label">Return by (optional)</span><input v-model="dueBack" type="date" class="input" /></label>
        </template>
        <label class="field"><span class="ledger-label">{{ acting.mode === 'fulfil' ? 'Note for them (optional)' : 'Reason' }}</span>
          <textarea v-model="note" class="input" rows="3" maxlength="2000" :required="acting.mode === 'reject'"
            :placeholder="acting.mode === 'fulfil' ? 'e.g. Collect it from the front desk.' : 'e.g. We have no budget for this until next quarter.'" />
        </label>
        <p v-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
        <button :class="acting.mode === 'fulfil' ? 'btn-ink' : 'btn-danger'" class="justify-self-end">{{ acting.mode === 'fulfil' ? 'Mark fulfilled' : 'Decline request' }}</button>
      </form>
    </Modal>
  </section>
</template>
