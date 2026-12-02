<script setup lang="ts">
// The public website's editable content. Services are edited here; the company profile and founder's note live on
// the Organization page; case studies are each project's "Profile" tab.
import { onMounted, reactive, ref } from "vue";
import api from "@/api/api";
import PageHeader from "../../components/app/ui/PageHeader.vue";
import Modal from "../../components/app/ui/Modal.vue";
import { confirmDialog } from "../../components/app/ui/confirm";
import { toast } from "../../components/app/ui/toast";
import { errorMessage } from "../../components/app/pm/pm";

interface Service { id: number; title: string; description: string; display_order: number }
const services = ref<Service[]>([]);
const loading = ref(true);
const editing = ref<Service | null>(null);
const open = ref(false);
const error = ref("");
const form = reactive({ title: "", description: "" });

async function load() {
  loading.value = true;
  try {
    services.value = (await api.get<Service[]>("services/")).data;
  } catch {
    toast.error("Could not load services.");
  } finally {
    loading.value = false;
  }
}
onMounted(load);

function edit(s: Service | null) {
  editing.value = s;
  Object.assign(form, { title: s?.title ?? "", description: s?.description ?? "" });
  error.value = "";
  open.value = true;
}
async function save() {
  try {
    if (editing.value) await api.patch(`services/${editing.value.id}/`, form);
    else await api.post("services/", { ...form, display_order: services.value.length });
    open.value = false;
    toast.success("Saved. The public site shows it straight away.");
    load();
  } catch (e) {
    error.value = errorMessage(e);
  }
}
async function remove(s: Service) {
  if (!(await confirmDialog({ title: `Remove “${s.title}” from the website?`, body: "Visitors will no longer see it.", confirmLabel: "Remove", danger: true }))) return;
  await api.delete(`services/${s.id}/`).then(load).catch((e) => toast.error(errorMessage(e)));
}
async function move(i: number, by: -1 | 1) {
  const list = [...services.value];
  const j = i + by;
  if (j < 0 || j >= list.length) return;
  [list[i], list[j]] = [list[j]!, list[i]!];
  services.value = list;
  try {
    await Promise.all(list.map((s, n) => (s.display_order === n ? null : api.patch(`services/${s.id}/`, { display_order: n }))));
    list.forEach((s, n) => (s.display_order = n));
  } catch {
    toast.error("Could not save the new order.");
    load();
  }
}
</script>

<template>
  <div class="grid gap-8">
    <PageHeader eyebrow="Administration · Public site" title="Website" description="Edit what visitors see on thimitech.com without touching code.">
      <template #actions>
        <a href="/" target="_blank" rel="noopener" class="btn-ghost">View the site ↗</a>
      </template>
    </PageHeader>

    <section aria-labelledby="web-services">
      <div class="mb-3 flex flex-wrap items-end gap-3">
        <div>
          <h2 id="web-services" class="text-lg font-medium">Services</h2>
          <p class="text-sm text-ink/60">Shown in the “Services” section, in this order.</p>
        </div>
        <span class="flex-1" />
        <button class="btn-ink" @click="edit(null)">Add service</button>
      </div>
      <div v-if="loading" class="h-32 rounded-xl bg-panel/70 motion-safe:animate-pulse" aria-busy="true" />
      <p v-else-if="!services.length" class="panel p-5 text-sm text-ink/60">No services yet. The site falls back to its built-in copy until you add some.</p>
      <ol v-else class="grid gap-2">
        <li v-for="(s, i) in services" :key="s.id" class="panel flex items-start gap-3 p-4">
          <span class="readout mt-0.5 w-6 shrink-0 text-sm text-ink/40">{{ i + 1 }}</span>
          <div class="min-w-0 flex-1">
            <p class="font-medium text-ink">{{ s.title }}</p>
            <p class="mt-1 line-clamp-2 text-sm text-ink/65">{{ s.description }}</p>
          </div>
          <div class="flex shrink-0 items-center gap-1">
            <button type="button" class="btn-ghost btn-sm !px-2" :disabled="i === 0" :aria-label="`Move ${s.title} up`" @click="move(i, -1)">↑</button>
            <button type="button" class="btn-ghost btn-sm !px-2" :disabled="i === services.length - 1" :aria-label="`Move ${s.title} down`" @click="move(i, 1)">↓</button>
            <button type="button" class="btn-ghost btn-sm" @click="edit(s)">Edit</button>
            <button type="button" class="btn-ghost btn-sm text-rust" @click="remove(s)">Remove</button>
          </div>
        </li>
      </ol>
    </section>

    <section aria-labelledby="web-more" class="grid gap-3 sm:grid-cols-2">
      <h2 id="web-more" class="sr-only">Other website content</h2>
      <RouterLink to="/app/organization" class="panel block p-5 hover:border-river/50">
        <p class="font-medium text-ink">Company profile, socials and founder's note →</p>
        <p class="mt-1 text-sm text-ink/60">Organization page → Edit. Feeds the hero, the founder's note and the footer.</p>
      </RouterLink>
      <RouterLink to="/app/projects" class="panel block p-5 hover:border-river/50">
        <p class="font-medium text-ink">Case studies →</p>
        <p class="mt-1 text-sm text-ink/60">Open a project → Profile, and make it public to show it under “Work”.</p>
      </RouterLink>
      <RouterLink to="/app/hiring" class="panel block p-5 hover:border-river/50">
        <p class="font-medium text-ink">Open roles →</p>
        <p class="mt-1 text-sm text-ink/60">Job postings on the “We're hiring” section and the apply form.</p>
      </RouterLink>
      <RouterLink to="/app/inquiries" class="panel block p-5 hover:border-river/50">
        <p class="font-medium text-ink">Contact form messages →</p>
        <p class="mt-1 text-sm text-ink/60">Everything visitors send from the site.</p>
      </RouterLink>
    </section>

    <Modal :open="open" :title="editing ? `Edit ${editing.title}` : 'Add service'" @close="open = false">
      <form class="grid gap-4" @submit.prevent="save">
        <label class="field"><span class="ledger-label">Title</span><input v-model="form.title" class="input" required maxlength="200" /></label>
        <label class="field"><span class="ledger-label">Description</span><textarea v-model="form.description" class="input" rows="5" required /></label>
        <p v-if="error" role="alert" class="text-sm text-rust">{{ error }}</p>
        <button class="btn-ink justify-self-end">Save</button>
      </form>
    </Modal>
  </div>
</template>
