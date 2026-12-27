<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ status: string; label?: string }>();

// Colour always comes with the word: moss = good, contour = waiting, rust = bad, sky = informational
const TONE: Record<string, string> = {
  present: "moss", approved: "moss", active: "moss", published: "moss", read: "moss",
  late: "contour", pending: "contour", scheduled: "contour", optional: "contour",
  absent: "rust", rejected: "rust", urgent: "rust", expired: "rust",
  on_leave: "sky", remote: "sky", holiday: "sky", info: "sky", event: "sky", hr: "sky", policy: "sky",
  // projects / inventory / finance
  done: "moss", available: "moss", paid: "moss", returned: "moss",
  review: "contour", maintenance: "contour", submitted: "contour", draft: "contour", high: "contour",
  active_task: "sky", assigned: "sky", issued: "sky", in_progress: "sky",
  overdue: "rust", cancelled: "rust", void: "rust", lost: "rust",
  // hiring / inquiries
  qualified: "sky", proposal: "contour", won: "moss", new: "contour", shortlisted: "sky", interview: "sky", selected: "moss", spam: "rust",
};

const CLASSES: Record<string, string> = {
  moss: "bg-moss/12 text-moss",
  contour: "bg-contour/18 text-contour-ink",
  rust: "bg-rust/10 text-rust",
  sky: "bg-sky/12 text-sky",
  neutral: "bg-ink/8 text-ink/75",
};

const cls = computed(() => CLASSES[TONE[props.status] ?? "neutral"]);
const text = computed(() => {
  const t = props.label ?? props.status.replace(/_/g, " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
});
</script>

<template>
  <span class="inline-flex items-center rounded-md px-2 py-0.5 text-xs leading-5 font-semibold whitespace-nowrap" :class="cls">{{ text }}</span>
</template>
