<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '@/api/api'
import type { Person } from './org'
import { useAuth } from '@/stores/auth'
import { startSupport } from '@/stores/support'
import Modal from '../ui/Modal.vue'
const { person } = defineProps<{ person: Person }>()
const { user, hasRole } = useAuth()
interface Work {
  projects: { id: number; name: string; key: string; archived: boolean; lead_id: number }[]
  tasks: { id: number; title: string; due_date: string | null; column__board__project_id: number }[]
  loans: {
    id: number
    asset__tag: string
    asset__name: string
    due_back: string | null
    returned_at: string | null
  }[]
}
const work = ref<Work>()
const failed = ref(false)
const open = ref(false)
const password = ref('')
const busy = ref(false)
const error = ref('')
async function load() {
  failed.value = false
  try {
    work.value = (await api.get<Work>(`org/people/${person.id}/work/`)).data
  } catch {
    failed.value = true
  }
}
onMounted(load)
function closeDialog() { open.value = false; password.value = ""; error.value = "" }
async function login() {
  busy.value = true
  try {
    const { data } = await api.post(`org/people/${person.id}/support/`, {
      password: password.value,
    })
    startSupport(data.ticket, data.seconds)
  } catch {
    error.value = 'Access denied. Check your admin password and account eligibility.'
  } finally {
    busy.value = false
    password.value = ''
  }
}
</script>
<template>
  <section class="panel my-5">
    <div class="panel-head">
      <h2 class="panel-title">Work & equipment</h2>
      <button
        v-if="
          hasRole('super_admin') &&
          person.is_active &&
          ['employee', 'manager'].includes(person.role)
        "
        class="btn-ghost btn-sm"
        @click="open = true"
      >
        Sign in as employee
      </button>
    </div>
    <button v-if="failed" class="btn-ghost m-4" @click="load">Retry work summary</button>
    <div v-else-if="work" class="grid gap-5 p-5 text-sm md:grid-cols-2">
      <div>
        <h3 class="mb-2 font-semibold">
          {{ work.projects.length }} visible projects · {{ work.tasks.length }} open tasks
        </h3>
        <div class="max-h-72 overflow-auto">
          <div v-for="p in work.projects" :key="p.id" class="border-t border-ink/10 py-2">
            <RouterLink :to="'/app/projects/' + p.id" class="font-medium text-flag hover:underline"
              >{{ p.name }} {{ p.lead_id === person.id ? ' · Lead' : '' }}
              {{ p.archived ? ' · Archived' : '' }}</RouterLink
            >
            <RouterLink
              v-for="t in work.tasks.filter((t) => t.column__board__project_id === p.id)"
              :key="t.id"
              :to="`/app/projects/${p.id}/work/board?issue=${p.key}-${t.id}`"
              class="flex justify-between gap-3 py-1 hover:text-flag"
              >{{ t.title }} <span class="shrink-0 text-xs">{{ t.due_date }}</span></RouterLink
            >
          </div>
        </div>
      </div>
      <div v-if="hasRole('hr_admin') || user?.id === person.id">
        <RouterLink
          class="font-semibold text-flag hover:underline"
          :to="hasRole('hr_admin') ? '/app/inventory' : '/app/my-assets'"
          >Equipment history ({{ work.loans.length }}) ↗</RouterLink
        >
        <ul class="mt-2 max-h-72 overflow-auto">
          <li v-for="a in work.loans" :key="a.id" class="border-t border-ink/10 py-2">
            {{ a.asset__name }} · {{ a.asset__tag
            }}<span class="block text-xs text-ink/70">{{
              a.returned_at
                ? 'Returned ' + a.returned_at.slice(0, 10)
                : a.due_back
                  ? 'Due ' + a.due_back
                  : 'On loan'
            }}</span>
          </li>
        </ul>
      </div>
    </div>
    <Modal
      :open="open"
      title="Sign in as employee"
      @close="closeDialog"
    >
      <form class="grid gap-4 text-sm" @submit.prevent="login">
        <p>
          View {{ person.full_name }}’s work tools for up to 10 minutes in this tab. Access is
          logged. Changes, finance, drive and email are disabled.
        </p>
        <label
          >Your super admin password<input
            v-model="password"
            type="password"
            class="input w-full"
            required
            autocomplete="current-password"
        /></label>
        <p v-if="error" role="alert" class="text-rust">{{ error }}</p>
        <button class="btn-primary" :disabled="busy">Start read-only session</button>
      </form>
    </Modal>
  </section>
</template>
