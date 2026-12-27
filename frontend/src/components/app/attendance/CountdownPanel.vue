<script setup lang="ts">
import { computed } from "vue";
import { fmtDay, type Countdown } from "./attendance";

/** One number to look forward to: internship days left, or days until salary. */
const props = defineProps<{ countdown: Countdown }>();
const intern = computed(() => (props.countdown.kind === "internship" ? props.countdown : null));
const unit = computed(() => `${props.countdown.days === 1 ? "day" : "days"} ${intern.value ? "left" : "to go"}`);
</script>

<template>
  <section class="panel h-full" aria-labelledby="countdown-title">
    <div class="panel-head"><h2 id="countdown-title" class="panel-title">{{ intern ? "Internship" : "Next salary" }}</h2></div>
    <div class="panel-body">
      <p v-if="countdown.days === null" class="text-sm text-ink/70">Ask HR to add your start date to see how many days are left.</p>
      <p v-else-if="intern && countdown.days === 0" class="text-lg font-semibold">All {{ intern.total }} days done. Congratulations!</p>
      <template v-else>
        <p class="flex items-baseline gap-2">
          <span class="readout text-5xl leading-none font-bold text-flag">{{ countdown.days }}</span>
          <span class="text-lg font-semibold">{{ unit }}</span>
        </p>
        <template v-if="intern">
          <svg viewBox="0 0 100 4" preserveAspectRatio="none" class="mt-4 h-2 w-full overflow-hidden rounded-full bg-panel" role="img" :aria-label="`${intern.done} of ${intern.total} internship days worked`">
            <rect :width="(100 * (intern.done ?? 0)) / (intern.total || 1)" height="4" class="fill-flag" />
          </svg>
          <p class="mt-2 text-sm text-ink/70">
            {{ intern.done }} of {{ intern.total }} days worked, Saturdays not counted.
            <template v-if="intern.date">Ends about {{ fmtDay(intern.date) }} if you don't miss a day.</template>
          </p>
        </template>
        <p v-else-if="countdown.date" class="mt-3 text-sm text-ink/70">Salary usually comes around {{ fmtDay(countdown.date) }}. The exact day can vary.</p>
      </template>
    </div>
  </section>
</template>
