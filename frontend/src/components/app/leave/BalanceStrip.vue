<script setup lang="ts">
import { type Balance, fmtDays } from "./leave";

defineProps<{ balances: Balance[]; loading: boolean; error: string; year: number }>();
defineEmits<{ retry: [] }>();

/** Share of the quota used (solid) and pending (hatched), as percentages. */
function bar(b: Balance) {
  if (!b.quota) return { used: 0, pending: 0 };
  const used = Math.min(100, (b.used / b.quota) * 100);
  return { used, pending: Math.min(100 - used, (b.pending / b.quota) * 100) };
}
</script>

<template>
  <section aria-labelledby="balance-heading">
    <h2 id="balance-heading" class="panel-title mb-3">Balances for {{ year }}</h2>

    <div v-if="loading" class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5" aria-busy="true" aria-label="Loading balances">
      <div v-for="i in 5" :key="i" class="h-[138px] rounded-xl border border-ink/15 bg-sheet/60 motion-safe:animate-pulse" />
    </div>

    <div v-else-if="error" class="panel flex flex-wrap items-center justify-between gap-3 px-5 py-4" role="alert">
      <p class="text-sm text-rust">{{ error }}</p>
      <button class="btn-ghost btn-sm" @click="$emit('retry')">Retry</button>
    </div>

    <p v-else-if="!balances.length" class="panel px-5 py-4 text-sm text-ink/65">No leave types are active yet.</p>

    <ul v-else class="panel grid grid-cols-2 gap-x-8 gap-y-6 px-5 py-5 md:grid-cols-3 xl:grid-cols-5">
      <li v-for="b in balances" :key="b.leave_type.id" class="flex min-w-0 flex-col">
        <p class="flex items-center gap-2 text-sm font-medium text-ink">
          <span class="h-2.5 w-2.5 shrink-0 rounded-full border border-ink/10" :style="{ background: b.leave_type.color || '#36508a' }" aria-hidden="true" />
          <span class="truncate">{{ b.leave_type.name }}</span>
        </p>

        <p class="mt-3 text-[28px] leading-none font-semibold text-ink">
          <template v-if="b.remaining !== null">{{ fmtDays(b.remaining) }}</template>
          <template v-else>Open</template>
          <span class="ml-1 text-xs font-normal text-ink/70">
            {{ b.remaining !== null ? "days left" : "no limit" }}
          </span>
        </p>

        <div
          v-if="b.quota"
          class="mt-3 flex h-1.5 overflow-hidden rounded-full bg-panel"
          role="img"
          :aria-label="`${fmtDays(b.used)} of ${fmtDays(b.quota)} days used, ${fmtDays(b.pending)} pending`"
        >
          <span class="h-full bg-river" :style="{ width: `${bar(b).used}%` }" />
          <span class="h-full bg-contour/60" :style="{ width: `${bar(b).pending}%` }" />
        </div>
        <div v-else class="mt-3 h-1.5" aria-hidden="true" />

        <p class="mt-2 text-[13px] text-ink/70">
          <template v-if="b.quota">{{ fmtDays(b.used) }} of {{ fmtDays(b.quota) }} used</template><template v-else>{{ fmtDays(b.used) }} used</template><template v-if="b.pending">, {{ fmtDays(b.pending) }} pending</template>
        </p>
      </li>
    </ul>
  </section>
</template>
