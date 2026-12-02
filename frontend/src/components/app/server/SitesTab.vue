<script setup lang="ts">
import { computed, ref } from "vue";
import { toast } from "@/components/app/ui/toast";
import { errorText } from "@/components/app/ai/ai";
import { ago, domainTone, serverApi, TONE_CLASS, type DomainRow } from "./server";

const props = defineProps<{ domains: DomainRow[]; checkedAt: string | null }>();
const emit = defineEmits<{ update: [domains: DomainRow[], at: string | null] }>();
const checking = ref(false);

async function checkNow() {
  checking.value = true;
  try {
    const d = await serverApi.domains(true);
    emit("update", d.domains, d.checked_at);
  } catch (e) {
    toast.error(errorText(e, "Couldn't check the sites."));
  } finally {
    checking.value = false;
  }
}

const sorted = computed(() => {
  const rank = { bad: 0, warn: 1, idle: 2, good: 3 } as const;
  return [...props.domains].sort((a, b) => rank[domainTone(a)] - rank[domainTone(b)] || a.host.localeCompare(b.host));
});
function label(d: DomainRow) {
  if (d.up === null) return "Not checked";
  if (!d.up) return d.error.startsWith("certificate") ? "Bad certificate" : d.error.includes("Name or service") ? "No DNS" : "Down";
  if (d.cert_days != null && d.cert_days < 14) return "Cert expiring";
  if ((d.ms ?? 0) > 3000) return "Slow";
  return "Up";
}
const summary = computed(() => ({ up: props.domains.filter((d) => d.up).length, total: props.domains.length }));
</script>

<template>
  <div class="grid grid-cols-1 gap-4">
    <div class="flex flex-wrap items-center gap-3">
      <p class="text-sm text-ink/70"><span class="readout font-medium text-ink">{{ summary.up }}</span> of {{ summary.total }} sites answering
        <span class="text-ink/45">· from nginx's enabled sites · checked {{ checkedAt ? ago(checkedAt) : "not yet" }}</span></p>
      <button type="button" class="btn-ink btn-sm ml-auto" :disabled="checking" @click="checkNow">{{ checking ? "Checking…" : "Check now" }}</button>
    </div>

    <ul class="panel divide-y divide-dashed divide-ink/10" aria-label="Sites">
      <li v-for="d in sorted" :key="d.host" class="grid gap-2 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:px-5">
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-2">
            <span class="rounded-full border px-2 text-[11px] leading-5 font-medium" :class="TONE_CLASS[domainTone(d)]">{{ label(d) }}</span>
            <a :href="`${d.ssl ? 'https' : 'http'}://${d.host}`" target="_blank" rel="noopener" class="truncate font-mono text-sm font-medium text-ink hover:underline">{{ d.host }}</a>
            <span v-if="!d.ssl" class="text-[11px] text-contour-ink">no HTTPS</span>
            <span v-if="!d.configured" class="text-[11px] text-ink/45">no longer in nginx</span>
          </div>
          <p class="mt-0.5 text-xs text-ink/55">
            <template v-if="d.status">HTTP {{ d.status }} · {{ d.ms }} ms</template>
            <template v-else-if="d.error"><span class="text-rust">{{ d.error }}</span></template>
            <template v-if="d.cert_days != null"> · certificate <span :class="d.cert_days < 14 ? 'font-medium text-rust' : ''">{{ d.cert_days }} days left</span></template>
            <template v-if="d.last_down"> · last down {{ ago(d.last_down) }}</template>
          </p>
        </div>
        <div class="flex items-center gap-4 sm:justify-end">
          <div v-if="d.history.length" class="flex h-5 items-end gap-px" role="img"
            :aria-label="`Last ${d.history.length} checks: ${d.history.filter((x) => !x).length} failed`">
            <span v-for="(ok, i) in d.history" :key="i" class="w-1 rounded-[1px]" :class="ok ? 'h-5 bg-moss/60' : 'h-2 bg-rust'" />
          </div>
          <dl class="grid grid-cols-2 gap-x-3 text-right text-[11px]">
            <dt class="text-ink/45">24 h</dt><dt class="text-ink/45">7 d</dt>
            <dd class="readout text-ink">{{ d.uptime_24h == null ? "—" : `${d.uptime_24h}%` }}</dd>
            <dd class="readout text-ink">{{ d.uptime_7d == null ? "—" : `${d.uptime_7d}%` }}</dd>
          </dl>
        </div>
      </li>
      <li v-if="!domains.length" class="px-5 py-10 text-center text-sm text-ink/50">No sites yet. The first check runs within 5 minutes, or press Check now.</li>
    </ul>
    <p class="text-xs text-ink/50">Each site is asked for its home page every 5 minutes. A site counts as down when it can't be reached or answers with a 5xx error; you are notified after two failed checks in a row, and again when it recovers.</p>
  </div>
</template>
