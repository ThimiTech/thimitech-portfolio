<script setup lang="ts">
// Shows a bill's photo or PDF, fetched with the session (bill files are never public URLs).
import { onBeforeUnmount, ref, watch } from 'vue'
import api from '@/api/api'
import Modal from '../ui/Modal.vue'
import { saveBlob, type Bill } from './finance'

const props = defineProps<{ bill: Bill | null; base: 'finance/bills' | 'finance/my-bills' }>()
const emit = defineEmits<{ close: [] }>()
const src = ref('')
const error = ref('')
const loading = ref(false)
let blob: Blob | null = null

function clear() {
  if (src.value) URL.revokeObjectURL(src.value)
  src.value = ''
  blob = null
}
watch(() => props.bill, async (b) => {
  clear()
  error.value = ''
  if (!b?.has_file) return
  loading.value = true
  try {
    blob = (await api.get<Blob>(`${props.base}/${b.id}/file/`, { responseType: 'blob' })).data
    src.value = URL.createObjectURL(b.file_type === 'pdf' ? new Blob([blob], { type: 'application/pdf' }) : blob)
  } catch {
    error.value = 'Could not load the bill picture.'
  } finally {
    loading.value = false
  }
}, { immediate: true })
onBeforeUnmount(clear)
const download = () => blob && props.bill && saveBlob(blob, `bill-${props.bill.bill_number}.${props.bill.file_type}`)
</script>

<template>
  <Modal :open="!!bill" :title="bill ? `Bill ${bill.bill_number} · ${bill.party_name}` : ''" width="max-w-3xl" @close="emit('close')">
    <div v-if="loading" class="h-[60vh] rounded-lg bg-panel/70 motion-safe:animate-pulse" aria-busy="true" />
    <p v-else-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
    <p v-else-if="!bill?.has_file" class="text-sm text-ink/60">No picture was attached to this bill.</p>
    <iframe v-else-if="bill?.file_type === 'pdf'" :src="src" :title="`Bill ${bill.bill_number}`" class="h-[70vh] w-full rounded-lg border border-ink/10 bg-paper" />
    <img v-else-if="src" :src="src" :alt="`Bill ${bill?.bill_number} from ${bill?.party_name}`" class="mx-auto max-h-[70vh] rounded-lg object-contain" />
    <div v-if="src" class="mt-3 text-right"><button type="button" class="btn-ghost btn-sm" @click="download">Download</button></div>
  </Modal>
</template>
