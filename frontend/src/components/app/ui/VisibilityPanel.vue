<script setup lang="ts">
// The "Visibility" tab of a document, note or drive file: the access-level ladder, who can open it, and the
// summary that people below its level see instead of the content. `endpoint` is the item's API path ("pm/notes/12/").
import { computed, ref, watch } from "vue";
import api from "@/api/api";
import { LEVEL_HINT, LEVEL_LABEL, type Level } from "@/stores/auth";
import { toast } from "./toast";

interface Payload {
  classification: Level;
  summary: string;
  can_edit: boolean;
  max_level: Level;
  levels: { level: Level; label: string; can_open: number }[];
  can_open: { id: number; name: string; role: string }[];
  below: number;
  audience: number;
}

const props = defineProps<{ endpoint: string; publicItem?: boolean }>();
const emit = defineEmits<{ (e: "changed", item: Record<string, unknown>): void }>();
const data = ref<Payload | null>(null);
const summary = ref("");
const loading = ref(true);
const saving = ref(false);
const error = ref("");

async function load() {
  loading.value = true;
  error.value = "";
  try {
    data.value = (await api.get<Payload>(`${props.endpoint}visibility/`)).data;
    summary.value = data.value.summary;
  } catch {
    error.value = "Could not load who can see this.";
  } finally {
    loading.value = false;
  }
}
watch(() => props.endpoint, load, { immediate: true });

function message(e: unknown) {
  const d = (e as { response?: { data?: Record<string, unknown> } }).response?.data;
  const first = d && Object.values(d)[0];
  return (Array.isArray(first) ? first[0] : first) as string || "Could not save. Please try again.";
}

async function save(patch: { classification?: Level; summary?: string }) {
  saving.value = true;
  try {
    const { data: item } = await api.patch(props.endpoint, patch);
    emit("changed", item);
    await load();
    toast.success(patch.classification ? `Now ${LEVEL_LABEL[patch.classification]}.` : "Summary saved.");
  } catch (e) {
    toast.error(message(e));
  } finally {
    saving.value = false;
  }
}

const level = computed(() => data.value?.classification ?? 1);
const dirty = computed(() => !!data.value && summary.value.trim() !== data.value.summary.trim());
function rowState(l: Level) {
  if (l >= level.value) return "open";
  return data.value?.summary ? "summary" : "hidden";
}
const pickable = (l: Level) => !!data.value?.can_edit && l <= data.value.max_level && l !== level.value && !(props.publicItem && l > 1);
</script>

<template>
  <div class="grid gap-5">
    <div v-if="loading" class="h-48 rounded-lg bg-panel/70 motion-safe:animate-pulse" aria-busy="true" />
    <p v-else-if="error" role="alert" class="text-sm text-rust">{{ error }} <button type="button" class="underline" @click="load">Retry</button></p>
    <template v-else-if="data">
      <section aria-labelledby="vis-ladder">
        <h3 id="vis-ladder" class="ledger-label mb-2">Access ladder</h3>
        <p class="mb-3 text-sm text-ink/65">
          People at <strong class="font-medium text-ink">{{ LEVEL_LABEL[level] }}</strong> and above open it.
          {{ data.summary ? "Everyone below sees only the summary." : "Everyone below does not see it at all." }}
        </p>
        <ol class="grid gap-1.5">
          <li v-for="row in data.levels" :key="row.level">
            <component
              :is="pickable(row.level) ? 'button' : 'div'"
              :type="pickable(row.level) ? 'button' : undefined"
              class="flex w-full items-center gap-3 rounded-lg border px-3.5 py-2.5 text-left transition-colors"
              :class="[
                row.level === level ? 'border-flag/60 bg-flag/10' : rowState(row.level) === 'open' ? 'border-moss/30 bg-moss/5' : 'border-dashed border-ink/15',
                pickable(row.level) ? 'hover:border-river/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flag/40' : '',
              ]"
              :aria-label="pickable(row.level) ? `Set access level to ${row.label}` : undefined"
              :disabled="saving || undefined"
              @click="pickable(row.level) && save({ classification: row.level })"
            >
              <span class="w-24 shrink-0 font-mono text-[11px] uppercase tracking-[0.08em]" :class="row.level === level ? 'text-flag' : 'text-ink/60'">{{ row.label }}</span>
              <span class="min-w-0 flex-1 text-xs text-ink/55">{{ LEVEL_HINT[row.level] }}</span>
              <span class="shrink-0 text-xs" :class="{ 'text-moss': rowState(row.level) === 'open', 'text-contour-ink': rowState(row.level) === 'summary', 'text-ink/40': rowState(row.level) === 'hidden' }">
                {{ rowState(row.level) === 'open' ? 'Opens it' : rowState(row.level) === 'summary' ? 'Sees summary' : 'Hidden' }}
              </span>
              <span class="readout w-16 shrink-0 text-right text-xs text-ink/50" :title="`${row.can_open} of ${data.audience} would open it at this level`">{{ row.can_open }}/{{ data.audience }}</span>
              <span v-if="row.level === level" class="sr-only">(current level)</span>
            </component>
          </li>
        </ol>
        <p v-if="data.can_edit" class="mt-2 text-[11px] text-ink/50">
          Click a level to move it. You can't set a level above your own clearance{{ publicItem ? ", and public items stay Internal" : "" }}.
        </p>
      </section>

      <section aria-labelledby="vis-summary">
        <h3 id="vis-summary" class="ledger-label mb-1.5">What people below {{ LEVEL_LABEL[level] }} see</h3>
        <template v-if="data.can_edit">
          <label for="vis-summary-text" class="sr-only">Summary for people below this level</label>
          <textarea id="vis-summary-text" v-model="summary" class="input" rows="3" maxlength="2000" :disabled="level === 1"
            :placeholder="level === 1 ? 'Everyone with access can open it, so no summary is needed.' : 'e.g. “Signed client contract. Ask the project lead if you need the terms.”'" />
          <div class="mt-2 flex items-center gap-3">
            <span class="text-[11px] text-ink/50">Leave it empty to keep the item completely hidden from them.</span>
            <button type="button" class="btn-ink btn-sm ml-auto" :disabled="!dirty || saving" @click="save({ summary: summary.trim() })">Save summary</button>
          </div>
        </template>
        <p v-else class="rounded-lg border border-dashed border-ink/15 px-3 py-2 text-sm text-ink/70">{{ data.summary || (level === 1 ? "Everyone with access opens it." : "Nothing. It is hidden from them.") }}</p>
      </section>

      <section aria-labelledby="vis-people">
        <h3 id="vis-people" class="ledger-label mb-1.5">Can open it · {{ data.can_open.length }}</h3>
        <ul class="flex flex-wrap gap-1.5">
          <li v-for="p in data.can_open" :key="p.id" class="rounded-full border border-ink/12 px-2.5 py-0.5 text-xs">
            {{ p.name }} <span class="text-ink/45">· {{ p.role }}</span>
          </li>
        </ul>
        <p v-if="data.below" class="mt-2 text-xs text-ink/55">
          {{ data.below }} {{ data.below === 1 ? "person" : "people" }} with access to this {{ data.summary ? "see only the summary" : "don't see it" }}.
        </p>
      </section>
    </template>
  </div>
</template>
