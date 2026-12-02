<script setup lang="ts">
import { computed } from "vue";
import { loadTone, TONE_CLASS, type Tone } from "./server";

/** One readout: a big value, a thin capacity bar, and a word when it needs attention (never colour alone). */
const props = defineProps<{ label: string; value: string; fraction: number | null; detail?: string; tone?: Tone }>();
const tone = computed<Tone>(() => props.tone ?? (props.fraction == null ? "idle" : loadTone(props.fraction)));
const width = computed(() => `${Math.min(100, Math.max(props.fraction == null ? 0 : 1.5, (props.fraction ?? 0) * 100))}%`);
const BAR: Record<Tone, string> = { good: "bg-ink/70", warn: "bg-contour", bad: "bg-rust", idle: "bg-ink/25" };
const WORD: Partial<Record<Tone, string>> = { warn: "Watch", bad: "High" };
</script>

<template>
  <div class="panel flex min-w-0 flex-col gap-2 px-4 py-3.5">
    <div class="flex items-center justify-between gap-2">
      <p class="ledger-label truncate">{{ label }}</p>
      <span v-if="WORD[tone]" class="rounded-full border px-1.5 text-[10.5px] leading-[17px] font-medium" :class="TONE_CLASS[tone]">{{ WORD[tone] }}</span>
    </div>
    <p class="readout text-2xl leading-none text-ink">{{ value }}</p>
    <div
      class="h-1.5 overflow-hidden rounded-full bg-ink/10"
      role="meter"
      :aria-label="label"
      :aria-valuenow="fraction == null ? undefined : Math.round(fraction * 100)"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-valuetext="value"
    >
      <div class="h-full rounded-full transition-[width] duration-500" :class="BAR[tone]" :style="{ width }" />
    </div>
    <p v-if="detail" class="truncate text-xs text-ink/55" :title="detail">{{ detail }}</p>
  </div>
</template>
