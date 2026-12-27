<script setup lang="ts">
import { SEASONS, season, setSeason } from "../../components/winter/season"
// My settings: theme template, light/dark mode, top-bar clocks and the dashboard layout. Saved to my account,
// so they follow me to every device.
import { computed } from "vue";
import api from "@/api/api";
import { useAuth } from "@/stores/auth";
import PageHeader from "../../components/app/ui/PageHeader.vue";
import { TEMPLATES, useTheme, type ThemeMode } from "../../components/app/ui/theme";
import { savePreferences } from "../../components/app/ui/preferences";
import { toast } from "../../components/app/ui/toast";
import { confirmDialog } from "../../components/app/ui/confirm";

const { user } = useAuth();
const { mode, template, forced, setMode, setTemplate } = useTheme();
const clocks = computed(() => user.value?.preferences?.clocks !== false);
const customised = computed(() => Object.keys(user.value?.preferences?.dashboard ?? {}).length > 0);

async function pick(id: string) {
  setSeason("none");
  setTemplate(id);
  await savePreferences({ template: id }).catch(() => toast.error("Applied here, but couldn't save it to your account."));
}
async function pickMode(m: ThemeMode) {
  setMode(m);
  if (user.value) user.value.theme = m;
  await api.patch("me/", { theme: m }).catch(() => {});
}
async function toggleClocks() {
  await savePreferences({ clocks: !clocks.value }).catch(() => toast.error("Couldn't save that."));
}
async function resetDashboard() {
  if (!(await confirmDialog({ title: "Reset your dashboard?", body: "Every panel goes back to its default place and size, and hidden panels come back.", confirmLabel: "Reset" }))) return;
  await savePreferences({ dashboard: {} }).then(() => toast.success("Dashboard reset.")).catch(() => toast.error("Couldn't reset it."));
}
const MODES: { id: ThemeMode; label: string }[] = [{ id: "light", label: "Light" }, { id: "dark", label: "Dark" }, { id: "system", label: "Match my device" }];
</script>

<template>
  <div class="grid grid-cols-1 gap-8">
    <PageHeader title="Settings" description="How the workspace looks and what your dashboard shows. Saved to your account on every device." />

    <section aria-labelledby="set-theme">
      <h2 id="set-theme" class="text-lg font-semibold">Theme</h2>
      <p class="mb-3 text-sm text-ink/70">A season recolours the website and the workspace on this browser.</p>
      <div class="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3" role="radiogroup" aria-label="Season">
        <button v-for="s in SEASONS" :key="s.id" type="button" role="radio" :aria-checked="season === s.id"
          class="panel flex items-start gap-3 p-4 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flag/40"
          :class="season === s.id ? '!border-flag ring-1 ring-flag/40' : 'hover:border-river/50'" @click="setSeason(s.id)">
          <span class="grid shrink-0 grid-cols-2 overflow-hidden rounded-lg border border-black/10" aria-hidden="true">
            <span v-for="c in s.swatch" :key="c" class="h-6 w-6" :style="{ background: c }" />
          </span>
          <span class="min-w-0"><span class="block font-medium text-ink">{{ s.name }}</span><span class="block text-xs text-ink/70">{{ s.hint }}</span></span>
        </button>
      </div>
      <p class="mb-3 text-sm text-ink/70">Workspace palettes, saved to your account. Choosing one turns the season off.</p>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3" role="radiogroup" aria-label="Theme template">
        <button v-for="t in TEMPLATES" :key="t.id" type="button" role="radio" :aria-checked="season === 'none' && template === t.id"
          class="panel flex items-start gap-3 p-4 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flag/40"
          :class="season === 'none' && template === t.id ? '!border-flag ring-1 ring-flag/40' : 'hover:border-river/50'" @click="pick(t.id)">
          <span class="grid shrink-0 grid-cols-2 overflow-hidden rounded-lg border border-black/10" aria-hidden="true">
            <span v-for="c in t.swatch" :key="c" class="h-6 w-6" :style="{ background: c }" />
          </span>
          <span class="min-w-0">
            <span class="flex items-center gap-2 font-medium text-ink">{{ t.name }}
              <svg v-if="season === 'none' && template === t.id" viewBox="0 0 24 24" class="h-4 w-4 text-flag" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="m5 12 5 5 9-10" /></svg></span>
            <span class="block text-xs text-ink/70">{{ t.hint }}</span>
          </span>
        </button>
      </div>
      <div class="mt-5">
        <p class="ledger-label mb-2">Mode</p>
        <p v-if="forced" class="text-sm text-ink/70">This template is always {{ forced }}.</p>
        <div v-else class="flex w-fit rounded-lg border border-ink/15 p-0.5" role="radiogroup" aria-label="Light or dark mode">
          <button v-for="m in MODES" :key="m.id" type="button" role="radio" :aria-checked="mode === m.id"
            class="rounded-md px-3.5 py-1 text-sm" :class="mode === m.id ? 'bg-flag/12 font-semibold text-flag' : 'text-ink/70 hover:text-ink'" @click="pickMode(m.id)">{{ m.label }}</button>
        </div>
      </div>
    </section>

    <section aria-labelledby="set-bar" class="panel p-5">
      <h2 id="set-bar" class="text-lg font-semibold">Top bar</h2>
      <label class="mt-3 flex items-start gap-3 text-sm">
        <input type="checkbox" class="mt-1 accent-flag" :checked="clocks" @change="toggleClocks" />
        <span>Show world clocks (Nepal, Dubai, Bhutan)<span class="block text-xs text-ink/65">Shown on wider screens. Hover a clock for the full date and UTC offset.</span></span>
      </label>
    </section>

    <section aria-labelledby="set-dash" class="panel p-5">
      <h2 id="set-dash" class="text-lg font-semibold">Dashboard</h2>
      <p class="mt-1 text-sm text-ink/70">Use <strong class="font-medium text-ink">Customise</strong> on the dashboard to drag panels around, resize or hide them.</p>
      <div class="mt-3 flex flex-wrap gap-2">
        <RouterLink to="/app?customise=1" class="btn-ink btn-sm">Customise dashboard</RouterLink>
        <button type="button" class="btn-ghost btn-sm" :disabled="!customised" @click="resetDashboard">Reset to default</button>
      </div>
    </section>
  </div>
</template>
