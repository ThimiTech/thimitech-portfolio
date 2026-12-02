<script setup lang="ts">
import { onMounted, ref } from "vue";
import { confirmDialog } from "@/components/app/ui/confirm";
import { toast } from "@/components/app/ui/toast";
import { errorText } from "@/components/app/ai/ai";
import { ago, serverApi, type AccessList } from "./server";

/** Who may see this page and start, stop or restart services. Super admins add and remove people. */
const props = defineProps<{ me: number }>();
const data = ref<AccessList | null>(null);
const pick = ref<number | "">("");
const error = ref("");

async function load() {
  try {
    data.value = await serverApi.access();
  } catch (e) {
    error.value = errorText(e, "Couldn't load the access list.");
  }
}
async function add() {
  if (!pick.value) return;
  try {
    await serverApi.grant(pick.value);
    pick.value = "";
    toast.success("Added.");
    load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't add them."));
  }
}
async function remove(id: number, name: string) {
  const self = id === props.me;
  if (!(await confirmDialog({ title: self ? "Remove your own access?" : `Remove ${name}?`,
    body: self ? "You won't see this page any more. As a super admin you can add yourself back here." : "They lose this page and every server operation straight away.",
    confirmLabel: "Remove", danger: true }))) return;
  try {
    await serverApi.revoke(id);
    if (self) window.location.assign("/app");
    else load();
  } catch (e) {
    toast.error(errorText(e, "Couldn't remove them."));
  }
}
onMounted(load);
</script>

<template>
  <div class="grid max-w-3xl grid-cols-1 gap-4">
    <p class="text-sm text-ink/65">Everyone on this list can see the server's health, start, stop and restart services, and change Claude's limits.
      Every operation is recorded in the audit trail. {{ data?.can_manage ? "" : "Only a super admin can change the list." }}</p>
    <p v-if="error" class="text-sm text-rust" role="alert">{{ error }}</p>
    <ul v-if="data" class="panel divide-y divide-dashed divide-ink/10" aria-label="People with server access">
      <li v-for="p in data.people" :key="p.id" class="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-3">
        <div class="min-w-0 flex-1">
          <p class="font-medium text-ink">{{ p.name }} <span v-if="p.id === me" class="text-xs font-normal text-ink/50">(you)</span></p>
          <p class="truncate text-xs text-ink/55">{{ p.email }} · {{ p.role.replace("_", " ") }} · since {{ ago(p.since) }}<template v-if="p.granted_by"> · added by {{ p.granted_by }}</template></p>
        </div>
        <button v-if="data.can_manage" type="button" class="btn-danger btn-sm" @click="remove(p.id, p.name)">Remove</button>
      </li>
      <li v-if="!data.people.length" class="px-5 py-8 text-center text-sm text-ink/50">Nobody has server access.</li>
    </ul>
    <form v-if="data?.can_manage && data.candidates?.length" class="flex flex-wrap items-end gap-2" @submit.prevent="add">
      <label class="field min-w-60 flex-1">
        <span class="ledger-label">Add someone</span>
        <select v-model="pick" class="input">
          <option value="" disabled>Choose a person…</option>
          <option v-for="c in data.candidates" :key="c.id" :value="c.id">{{ c.name }} · {{ c.email }}</option>
        </select>
      </label>
      <button type="submit" class="btn-ink" :disabled="!pick">Give server access</button>
    </form>
  </div>
</template>
