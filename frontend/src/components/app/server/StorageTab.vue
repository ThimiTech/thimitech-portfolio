<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { toast } from "@/components/app/ui/toast";
import { errorText } from "@/components/app/ai/ai";
import ResourceMeter from "./ResourceMeter.vue";
import { ago, bytes, serverApi, span, type DiskReport } from "./server";

/** Filesystems now, and the size of each hosted project (measured 4x a day at idle disk priority, or on request). */
const data = ref<DiskReport | null>(null);
const error = ref("");
let timer: number | undefined;

async function load() {
  window.clearTimeout(timer);
  try {
    data.value = await serverApi.disk();
    error.value = "";
  } catch (e) {
    error.value = errorText(e, "Couldn't read the disk.");
  }
  if (data.value?.scanning) timer = window.setTimeout(load, 10000);
}
async function scan() {
  try {
    await serverApi.scanDisk();
    toast.info("Measuring. This runs at the lowest disk priority and can take a few minutes.");
    load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't start the scan."));
  }
}
onMounted(load);
onBeforeUnmount(() => window.clearTimeout(timer));

const rows = computed(() => data.value?.scan?.rows ?? []);
const largest = computed(() => Math.max(1, ...rows.value.map((r) => r.bytes)));
const total = computed(() => rows.value.reduce((s, r) => s + r.bytes, 0));
</script>

<template>
  <div class="grid grid-cols-1 gap-6">
    <p v-if="error" class="text-sm text-rust" role="alert">{{ error }}</p>
    <div v-if="data?.disks.length" class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <ResourceMeter v-for="d in data.disks" :key="d.device" :label="d.mount" :value="`${bytes(d.used)} used`" :fraction="d.used / d.total"
        :detail="`${bytes(d.free)} free of ${bytes(d.total)} · ${d.device}`" />
    </div>

    <section class="panel" aria-labelledby="st-projects">
      <div class="panel-head flex-wrap">
        <h2 id="st-projects" class="font-medium">Space per project</h2>
        <div class="flex items-center gap-3">
          <span v-if="data?.scan" class="text-xs text-ink/50">Measured {{ ago(data.scan.at) }} in {{ span(data.scan.seconds) }}<template v-if="data.scan.requested_by"> · by {{ data.scan.requested_by }}</template></span>
          <button type="button" class="btn-ghost btn-sm" :disabled="data?.scanning" @click="scan">{{ data?.scanning ? "Measuring…" : "Measure now" }}</button>
        </div>
      </div>
      <ul v-if="rows.length" class="divide-y divide-dashed divide-ink/10">
        <li v-for="r in rows" :key="r.path" class="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-5 py-2.5">
          <div class="min-w-0">
            <p class="truncate text-sm"><span class="font-medium text-ink">{{ r.project || r.path.split("/").pop() }}</span>
              <span class="ml-2 font-mono text-[11px] text-ink/45">{{ r.path }}</span></p>
            <div class="mt-1 h-1.5 overflow-hidden rounded-full bg-ink/10" aria-hidden="true">
              <div class="h-full rounded-full bg-[var(--color-chart-in)]" :style="{ width: `${Math.max(0.5, (r.bytes / largest) * 100)}%` }" />
            </div>
          </div>
          <div class="text-right">
            <p class="readout text-sm text-ink">{{ bytes(r.bytes) }}</p>
            <p v-if="r.change" class="readout text-[11px]" :class="r.change > 0 ? 'text-contour-ink' : 'text-moss'">{{ r.change > 0 ? "+" : "" }}{{ bytes(r.change) }} / day</p>
          </div>
        </li>
        <li class="flex justify-between px-5 py-2.5 text-sm"><span class="text-ink/60">Total measured</span><span class="readout font-medium">{{ bytes(total) }}</span></li>
      </ul>
      <p v-else class="px-5 py-10 text-center text-sm text-ink/50">
        {{ data?.scanning ? "Measuring now…" : "Not measured yet. It runs 4 times a day, or press Measure now." }}
      </p>
    </section>
  </div>
</template>
