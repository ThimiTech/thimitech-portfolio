<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import api from '@/api/api'
import Modal from '../ui/Modal.vue'
import { errorMessage } from '../pm/pm'
import { type Asset, type Category } from './inventory'
const props = defineProps<{ open: boolean; asset: Asset | null; categories: Category[] }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const busy = ref(false)
const error = ref('')
const photo = ref<File | null>(null)
const preview = ref('')
const removePhoto = ref(false)
function pickPhoto(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0] ?? null
  if (f && f.size > 8 * 1024 * 1024) return (error.value = 'Photos must be 8 MB or smaller.')
  if (preview.value) URL.revokeObjectURL(preview.value)
  photo.value = f
  preview.value = f ? URL.createObjectURL(f) : ''
  removePhoto.value = false
}
function clearPhoto() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  photo.value = null
  preview.value = ''
  removePhoto.value = !!props.asset?.photo_url
}
const form = reactive({
  tag: '',
  name: '',
  category: 0,
  serial_number: '',
  location: '',
  purchase_date: '',
  purchase_cost: '',
  currency: 'NPR',
  status: 'available',
  notes: '',
})
watch(
  () => props.open,
  (open) => {
    if (!open) return
    const a = props.asset
    error.value = ''
    if (preview.value) URL.revokeObjectURL(preview.value)
    photo.value = null
    preview.value = ''
    removePhoto.value = false
    Object.assign(form, {
      tag: a?.tag || '',
      name: a?.name || '',
      category: a?.category || props.categories[0]?.id || 0,
      serial_number: a?.serial_number || '',
      location: a?.location || '',
      purchase_date: a?.purchase_date || '',
      purchase_cost: a?.purchase_cost || '',
      currency: a?.currency || 'NPR',
      status: a?.status || 'available',
      notes: a?.notes || '',
    })
  },
)
async function save() {
  busy.value = true
  error.value = ''
  const payload = {
    ...form,
    purchase_date: form.purchase_date || null,
    purchase_cost: form.purchase_cost === '' ? null : form.purchase_cost,
    ...(removePhoto.value ? { remove_photo: true } : {}),
  }
  try {
    const { data } = props.asset
      ? await api.patch<Asset>(`inventory/assets/${props.asset.id}/`, payload)
      : await api.post<Asset>('inventory/assets/', payload)
    if (photo.value) {
      const body = new FormData()
      body.append('photo', photo.value)
      await api.patch(`inventory/assets/${data.id}/`, body)
    }
    emit('saved')
    emit('close')
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <Modal
    :open="open"
    :title="asset ? 'Edit ' + asset.tag : 'Register asset'"
    width="max-w-2xl"
    @close="emit('close')"
    ><form class="grid grid-cols-1 gap-4" @submit.prevent="save">
      <div class="grid grid-cols-2 gap-3">
        <label class="field"
          ><span class="ledger-label">Asset tag</span
          ><input
            v-model="form.tag"
            class="input"
            required
            maxlength="40"
            placeholder="TT-001" /></label
        ><label class="field"
          ><span class="ledger-label">Category</span
          ><select v-model="form.category" class="input" required>
            <option :value="0" disabled>Select category</option>
            <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select></label
        >
      </div>
      <label class="field"
        ><span class="ledger-label">Asset name</span
        ><input v-model="form.name" class="input" required maxlength="200"
      /></label>
      <div class="grid grid-cols-2 gap-3">
        <label class="field"
          ><span class="ledger-label">Serial number</span
          ><input v-model="form.serial_number" class="input" maxlength="120" /></label
        ><label class="field"
          ><span class="ledger-label">Location</span
          ><input v-model="form.location" class="input" maxlength="200"
        /></label>
      </div>
      <div class="grid grid-cols-2 gap-3">
        <label class="field"
          ><span class="ledger-label">Purchase date</span
          ><input v-model="form.purchase_date" type="date" class="input" /></label
        ><label class="field"
          ><span class="ledger-label">Purchase cost</span
          ><input
            v-model="form.purchase_cost"
            type="number"
            min="0"
            max="9999999999.99"
            step="0.01"
            class="input"
        /></label>
      </div>
      <div class="grid grid-cols-2 gap-3">
        <label class="field"
          ><span class="ledger-label">Currency</span
          ><input
            v-model="form.currency"
            class="input"
            pattern="[A-Z]{3}"
            maxlength="3"
            required /></label
        ><label class="field"
          ><span class="ledger-label">Status</span
          ><select v-model="form.status" class="input" :disabled="asset?.status === 'assigned'">
            <option value="available">Available</option>
            <option v-if="asset?.status === 'assigned'" value="assigned">Assigned</option>
            <option value="maintenance">Maintenance</option>
            <option value="retired">Retired</option>
          </select></label
        >
      </div>
      <p v-if="asset?.status === 'assigned'" class="text-xs text-ink/70">
        Return this asset before changing its availability.
      </p>
      <div class="flex items-center gap-4">
        <div class="h-20 w-20 shrink-0 overflow-hidden rounded-lg border border-ink/10 bg-panel/50">
          <img v-if="preview || (asset?.photo_url && !removePhoto)" :src="preview || asset!.photo_url!" alt="Asset photo" class="h-full w-full object-cover" />
          <svg v-else viewBox="0 0 24 24" class="m-auto mt-6 h-8 w-8 text-ink/25" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="9" cy="11" r="2" /><path d="m21 17-5-5-8 8" /></svg>
        </div>
        <div class="grid gap-1.5">
          <span class="ledger-label">Photo</span>
          <div class="flex gap-2">
            <label class="btn-ghost btn-sm cursor-pointer">{{ preview || asset?.photo_url ? 'Replace photo' : 'Add photo' }}
              <input type="file" accept="image/jpeg,image/png,image/webp" class="sr-only" @change="pickPhoto" /></label>
            <button v-if="preview || (asset?.photo_url && !removePhoto)" type="button" class="btn-ghost btn-sm text-rust" @click="clearPhoto">Remove</button>
          </div>
          <span class="text-xs text-ink/65">JPG, PNG or WebP · up to 8 MB. Shows its condition and helps find it.</span>
        </div>
      </div>
      <label class="field"
        ><span class="ledger-label">Notes</span
        ><textarea v-model="form.notes" class="input" rows="3" />
      </label>
      <p v-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
      <button class="btn-ink justify-self-end" :disabled="busy || !form.category">
        {{ busy ? 'Saving…' : 'Save asset' }}
      </button>
    </form></Modal
  >
</template>
