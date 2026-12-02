<script setup lang="ts">
// Documents/notes above my access level that come with a summary: I learn they exist and what they are about,
// never their content. Renders nothing when there are none.
import { computed, ref, watch } from 'vue'
import api from '@/api/api'
import { LEVEL_LABEL } from '@/stores/auth'
import AccessBadge from '../ui/AccessBadge.vue'
import type { LockedItem } from './pm'

const props = defineProps<{ project: number; kind: LockedItem['kind'] }>()
const all = ref<LockedItem[]>([])
const items = computed(() => all.value.filter((i) => i.kind === props.kind))
watch(() => props.project, async (id) => {
  all.value = (await api.get<LockedItem[]>('pm/locked/', { params: { project: id } }).catch(() => ({ data: [] as LockedItem[] }))).data
}, { immediate: true })
</script>

<template>
  <section v-if="items.length" class="mt-6" aria-labelledby="locked-title">
    <h3 id="locked-title" class="ledger-label mb-2">Above your access level · {{ items.length }}</h3>
    <ul class="grid gap-2 sm:grid-cols-2">
      <li v-for="i in items" :key="`${i.kind}-${i.id}`" class="rounded-lg border border-dashed border-ink/20 bg-panel/30 p-3.5">
        <p class="flex items-center gap-2 text-sm font-medium text-ink/80">
          <svg viewBox="0 0 24 24" class="h-3.5 w-3.5 shrink-0 text-ink/45" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>
          <span class="min-w-0 flex-1 truncate">{{ i.title }}</span>
          <AccessBadge :level="i.classification" />
        </p>
        <p class="mt-1.5 text-sm text-ink/65">{{ i.summary }}</p>
        <p class="mt-1.5 text-[11px] text-ink/45">You need {{ LEVEL_LABEL[i.classification] }} clearance to open it.<template v-if="i.folder"> · {{ i.folder }}</template></p>
      </li>
    </ul>
  </section>
</template>
