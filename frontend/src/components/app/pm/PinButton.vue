<script setup lang="ts">
// Pin a project to your dashboard (personal; nobody else sees your pins).
import { ref } from 'vue'
import api from '@/api/api'
import { toast } from '../ui/toast'

const props = defineProps<{ projectId: number; name: string; compact?: boolean }>()
const pinned = defineModel<boolean>({ default: false })
const busy = ref(false)

async function toggle() {
  busy.value = true
  const next = !pinned.value
  try {
    await (next ? api.post(`pm/projects/${props.projectId}/pin/`) : api.delete(`pm/projects/${props.projectId}/pin/`))
    pinned.value = next
    toast.success(next ? `${props.name} is pinned to your dashboard.` : `${props.name} was unpinned.`)
  } catch {
    toast.error('Could not change the pin. Please try again.')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button
    type="button"
    :class="compact ? 'rounded-full p-1.5 hover:bg-panel' : 'btn-ghost btn-sm'"
    class="inline-flex items-center gap-1.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flag/40"
    :aria-pressed="pinned"
    :aria-label="compact ? (pinned ? `Unpin ${name} from dashboard` : `Pin ${name} to dashboard`) : undefined"
    :title="pinned ? 'Unpin from dashboard' : 'Pin to dashboard'"
    :disabled="busy"
    @click.stop.prevent="toggle"
  >
    <svg viewBox="0 0 24 24" class="h-4 w-4" :class="pinned ? 'text-flag' : 'text-ink/45'" :fill="pinned ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="2" aria-hidden="true">
      <path d="M9 4h6l-1 5 4 4H6l4-4-1-5ZM12 13v7" stroke-linejoin="round" stroke-linecap="round" />
    </svg>
    <span v-if="!compact">{{ pinned ? 'Pinned' : 'Pin to dashboard' }}</span>
  </button>
</template>
