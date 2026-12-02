<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { stepFailed, type Step } from "./transcript";

/** A run of tool calls. Short runs and the one still working stay open; longer finished runs fold to one line. */
const props = defineProps<{ steps: Step[]; live: boolean; latest: boolean }>();
const failed = computed(() => props.steps.filter(stepFailed).length);
const pending = computed(() => props.steps.some((s) => s.tool && !s.result));
const open = ref(props.steps.length <= 3 || (props.latest && props.live));
watch(() => props.latest && props.live, (v) => v && (open.value = true));

const names = computed(() => {
  const seen = new Map<string, number>();
  for (const s of props.steps) {
    const n = s.tool?.data.name ?? "output";
    seen.set(n, (seen.get(n) ?? 0) + 1);
  }
  return [...seen].map(([n, c]) => (c > 1 ? `${n} ×${c}` : n)).join(" · ");
});

function input(s: Step) {
  try {
    return JSON.stringify(JSON.parse(s.tool?.data.input || "{}"), null, 2);
  } catch {
    return s.tool?.data.input || "";
  }
}
function firstLine(text: string) {
  return text.split("\n").find((l) => l.trim())?.slice(0, 140) || "(no output)";
}
</script>

<template>
  <div class="rounded-xl border border-ink/10 bg-sheet/70">
    <button type="button" class="flex w-full items-center gap-2 px-3 py-2 text-left text-xs" :aria-expanded="open" @click="open = !open">
      <span class="grid h-4 w-4 shrink-0 place-items-center text-ink/45 transition-transform" :class="open ? 'rotate-90' : ''" aria-hidden="true">›</span>
      <span class="font-medium text-ink/75">{{ steps.length }} step{{ steps.length === 1 ? "" : "s" }}</span>
      <span class="min-w-0 flex-1 truncate font-mono text-ink/45">{{ names }}</span>
      <span v-if="pending && live" class="flex items-center gap-1 text-sky"><span class="h-1.5 w-1.5 animate-pulse rounded-full bg-sky" aria-hidden="true" />working</span>
      <span v-if="failed" class="rounded-full border border-rust/30 bg-rust/10 px-1.5 leading-4 text-rust">{{ failed }} failed</span>
    </button>
    <ol v-if="open" class="grid gap-px border-t border-dashed border-ink/10 py-1">
      <li v-for="s in steps" :key="s.key">
        <details class="group">
          <summary class="flex cursor-pointer list-none items-center gap-2 px-3 py-1.5 font-mono text-xs hover:bg-panel/50 [&::-webkit-details-marker]:hidden">
            <span class="grid h-4 w-4 shrink-0 place-items-center rounded-full text-[10px]"
              :class="!s.result ? (live ? 'text-sky' : 'text-ink/35') : stepFailed(s) ? 'bg-rust/15 text-rust' : 'bg-moss/15 text-moss'"
              :aria-label="!s.result ? (live ? 'running' : 'no output') : stepFailed(s) ? 'failed' : 'done'">
              <span v-if="!s.result && live" class="h-2 w-2 animate-pulse rounded-full bg-sky" />
              <template v-else-if="!s.result">·</template>
              <template v-else-if="stepFailed(s)">✕</template>
              <template v-else>✓</template>
            </span>
            <span class="shrink-0 rounded bg-ink/[0.06] px-1.5 py-0.5 font-semibold text-ink">{{ s.tool?.data.name ?? "output" }}</span>
            <span class="min-w-0 flex-1 truncate text-ink/65">{{ s.tool?.text || (s.result ? firstLine(s.result.text) : "") }}</span>
          </summary>
          <div class="grid gap-2 px-3 pt-1 pb-3 pl-9">
            <pre v-if="s.tool" class="max-h-64 overflow-auto rounded-lg bg-ink/[0.04] p-2 font-mono text-[11px] whitespace-pre-wrap break-all text-ink/75">{{ input(s) }}</pre>
            <template v-if="s.result">
              <p class="ledger-label" :class="stepFailed(s) ? 'text-rust' : ''">{{ stepFailed(s) ? "Error" : "Output" }}</p>
              <pre class="max-h-72 overflow-auto rounded-lg p-2 font-mono text-[11px] whitespace-pre-wrap break-all"
                :class="stepFailed(s) ? 'bg-rust/5 text-rust' : 'bg-ink/[0.04] text-ink/70'">{{ s.result.text || "(empty)" }}</pre>
            </template>
          </div>
        </details>
      </li>
    </ol>
  </div>
</template>
