<script setup lang="ts">
import type { ProjectHealth } from './oversight'
import { label } from './oversight'
defineProps<{ projects: ProjectHealth[] }>()
</script>
<template>
  <p v-if="!projects.length" class="py-8 text-sm text-ink/70">
    No active projects. Delivery health will appear when projects are created.
  </p>
  <div v-else class="relative overflow-x-auto">
    <table class="ledger-table">
      <caption class="sr-only">
        Active project health
      </caption>
      <thead>
        <tr>
          <th>Project</th>
          <th>Health</th>
          <th>Completion</th>
          <th>Overdue tasks</th>
          <th>Due date</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in projects" :key="p.id">
          <td>
            <RouterLink
              :to="`/app/projects/${p.id}`"
              class="font-medium underline decoration-ink/25 underline-offset-4 hover:decoration-flag"
              >{{ p.name }}</RouterLink
            ><span class="mt-1 block text-xs text-ink/70">{{ p.key }}</span>
          </td>
          <td>
            <span
              class="rounded-md px-2 py-1 text-xs font-semibold whitespace-nowrap"
              :class="
                p.health === 'at_risk'
                  ? 'bg-rust/10 text-rust'
                  : 'bg-ink/8 text-ink/75'
              "
              >{{ label(p.health) }}</span
            >
          </td>
          <td class="min-w-36">
            <div class="h-1.5 overflow-hidden rounded-full bg-panel" aria-hidden="true">
              <div class="h-full bg-river" :style="{ width: `${p.percent}%` }" />
            </div>
            <p class="mt-2 text-xs text-ink/70">
              {{ p.done }}/{{ p.total }} tasks · {{ p.percent }}%
            </p>
          </td>
          <td>{{ p.overdue }}</td>
          <td class="whitespace-nowrap">{{ p.due_date || 'Unscheduled' }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
