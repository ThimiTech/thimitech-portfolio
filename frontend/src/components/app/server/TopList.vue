<script setup lang="ts">
import { computed } from "vue";
import { count as fmtCount, type TopRow } from "./server";

/** A ranked list with a share bar per row: the number is always written out, the bar only shows proportion. */
const props = withDefaults(
  defineProps<{ title: string; rows?: TopRow[]; total?: number; empty?: string; mono?: boolean; tone?: "in" | "out"; limit?: number }>(),
  { rows: () => [], total: 0, empty: "Nothing yet.", mono: true, tone: "in", limit: 10 },
);
const shown = computed(() => props.rows.slice(0, props.limit));
const max = computed(() => Math.max(1, ...shown.value.map((r) => r.count)));
const color = computed(() => (props.tone === "out" ? "var(--color-chart-out)" : "var(--color-chart-in)"));
function share(n: number) {
  return props.total ? ` · ${((n / props.total) * 100).toFixed(n / props.total < 0.1 ? 1 : 0)}%` : "";
}
</script>

<template>
  <section class="panel min-w-0" :aria-label="title">
    <h3 class="panel-head text-sm font-medium">
      <slot name="title">{{ title }}</slot>
    </h3>
    <ol v-if="shown.length" class="divide-y divide-dashed divide-ink/10">
      <li v-for="r in shown" :key="r.key" class="relative px-4 py-1.5" :title="`${r.key}: ${r.count.toLocaleString()}${share(r.count)}`">
        <span class="absolute inset-y-1 left-0 rounded-r-[4px] opacity-15" :style="{ width: `${(r.count / max) * 100}%`, background: color }" aria-hidden="true" />
        <span class="relative flex items-baseline gap-3 text-xs">
          <slot name="key" :row="r">
            <span class="min-w-0 flex-1 truncate text-ink/80" :class="mono ? 'font-mono' : ''">{{ r.key }}</span>
          </slot>
          <span class="readout shrink-0 text-ink">{{ fmtCount(r.count) }}</span>
        </span>
      </li>
    </ol>
    <p v-else class="px-4 py-6 text-center text-xs text-ink/45">{{ empty }}</p>
  </section>
</template>
