<script setup lang="ts">
import { ref, computed } from 'vue'
import api from '@/api/api'
import { useAuth } from '@/stores/auth'
import Modal from '../ui/Modal.vue'
import type { Direction, Organization } from './org'

const props = defineProps<{ org: Organization }>()
const emit = defineEmits<{ saved: [Organization] }>()
const { hasRole } = useAuth()
const plan = computed(() => props.org.direction)
const blank: Direction = {
  vision: '',
  strategy: '',
  values: '',
  goal: '',
  owner: '',
  review: null,
  current: 0,
  target: 1,
}
const draft = ref({ ...blank })
const open = ref(false)
const busy = ref(false)
const error = ref('')
const fields = [
  ['vision', 'Vision', 'What should become possible for our customers in three years?'],
  [
    'strategy',
    'Strategy',
    'Which customer problem will we solve first? Where can AI help, and who verifies the result?',
  ],
  ['values', 'Values', 'What will we protect even when it costs us a sale?'],
] as const
function edit() {
  draft.value = { ...blank, ...plan.value }
  error.value = ''
  open.value = true
}
function sample() {
  draft.value = {
    vision: 'Help field teams make reliable decisions from maps and records they can trust.',
    strategy:
      'Interview surveying and engineering firms about the last time field data had to be reworked. Test a paid discovery project on one real dataset. Use AI to flag inconsistencies and have a GIS specialist verify the findings before delivery.',
    values:
      'Protect client data. Show the source and uncertainty of each result. Leave clients able to run their own tools.',
    goal: 'Qualified conversations with buyers in 30 days',
    owner: 'Founder',
    review: null,
    current: 0,
    target: 5,
  }
}
async function save() {
  busy.value = true
  try {
    const result = await api.patch<Organization>('org/organization/', {
      direction: { ...draft.value, review: draft.value.review || null },
    })
    emit('saved', result.data)
    open.value = false
  } catch {
    error.value =
      'Could not save. Check the dates, text lengths and whole-number targets, then try again.'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section class="panel mb-6 overflow-hidden">
    <div class="panel-head">
      <h2 class="panel-title">Company direction</h2>
      <button v-if="hasRole('super_admin')" class="btn-primary btn-sm" @click="edit">
        {{ plan?.target ? 'Edit plan' : 'Set direction' }}
      </button>
    </div>
    <div v-if="plan?.target" class="p-5">
      <div v-if="plan.goal" class="mb-6 rounded-lg bg-flag/8 p-4">
        <div class="flex flex-wrap justify-between gap-2 font-semibold">
          <h3>{{ plan.goal }}</h3>
          <span class="readout">{{ plan.current }} / {{ plan.target }}</span>
        </div>
        <progress
          class="my-2 h-2 w-full accent-flag"
          :value="plan.current"
          :max="plan.target"
          :aria-label="plan.goal"
        />
        <p class="text-sm">
          {{ plan.owner }} <span v-if="plan.review"> · Review on {{ plan.review }}</span>
        </p>
      </div>
      <div class="grid gap-5 md:grid-cols-3">
        <div v-for="[key, label] in fields" :key="key">
          <h3 class="mb-1 font-semibold text-flag">{{ label }}</h3>
          <p class="text-sm leading-relaxed whitespace-pre-line wrap-anywhere">
            {{ plan[key] || 'Open for discussion' }}
          </p>
        </div>
      </div>
    </div>
    <p v-else class="p-5 text-sm text-ink/70">
      No plan shared yet. Start with one customer problem and a measurable outcome.
    </p>
    <Modal :open="open" title="Company direction" width="max-w-2xl" @close="open = false">
      <form class="grid gap-4 text-sm" @submit.prevent="save">
        <button
          v-if="
            !plan?.target &&
            !draft.vision &&
            !draft.strategy &&
            !draft.values &&
            !draft.goal &&
            !draft.owner &&
            !draft.review &&
            !draft.current &&
            draft.target === 1
          "
          type="button"
          class="btn-ghost"
          @click="sample"
        >
          Start with a geospatial services draft
        </button>
        <label v-for="[key, label, prompt] in fields" :key="key"
          >{{ label }}
          <textarea
            v-model="draft[key]"
            class="input mt-1 w-full"
            rows="3"
            :maxlength="key === 'strategy' ? 2400 : 1200"
            :placeholder="prompt"
          />
        </label>
        <label
          >Goal and unit<input
            v-model.trim="draft.goal"
            class="input mt-1 w-full"
            maxlength="300"
            placeholder="Paid pilots completed this quarter"
        /></label>
        <div class="grid grid-cols-2 gap-3">
          <label
            >Current<input
              v-model.number="draft.current"
              class="input w-full"
              type="number"
              required
              min="0"
              max="1000000000"
          /></label>
          <label
            >Target<input
              v-model.number="draft.target"
              class="input w-full"
              type="number"
              required
              min="1"
              max="1000000000"
          /></label>
          <label>Owner<input v-model="draft.owner" class="input w-full" maxlength="100" /></label>
          <label
            >Review date<input v-model="draft.review" type="date" class="input w-full"
          /></label>
        </div>
        <p v-if="error" role="alert" class="text-rust">{{ error }}</p>
        <button class="btn-primary" :disabled="busy">Save and share with staff</button>
      </form>
    </Modal>
  </section>
</template>
