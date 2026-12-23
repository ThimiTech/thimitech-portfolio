<script setup lang="ts">
// Personal to-dos on the dashboard: type and press Enter to add, tick to finish. Private to you.
import { computed, ref, watch } from "vue";
import api from "@/api/api";
import { toast } from "../ui/toast";

export interface Todo { id: number; text: string; done: boolean; done_at: string | null; due_date: string | null; position: number }

const props = defineProps<{ initial: Todo[] }>();
const items = ref<Todo[]>([...props.initial]);
const done = ref<Todo[]>([]);
const text = ref("");
const due = ref("");
const showDue = ref(false);
const showDone = ref(false);
const busy = ref(false);
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kathmandu" }).format(new Date());

watch(() => props.initial, (v) => (items.value = [...v]));

const overdue = (t: Todo) => !!t.due_date && t.due_date < today;
const dueLabel = (d: string) =>
  d === today ? "Today" : new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" }).format(new Date(d + "T00:00:00"));
const openCount = computed(() => items.value.length);

async function add() {
  const value = text.value.trim();
  if (!value || busy.value) return;
  busy.value = true;
  try {
    const { data } = await api.post<Todo>("todos/", { text: value, due_date: due.value || null });
    items.value.unshift(data);
    text.value = "";
    due.value = "";
    showDue.value = false;
  } catch {
    toast.error("Couldn't add that to-do.");
  } finally {
    busy.value = false;
  }
}

async function toggle(t: Todo) {
  const was = t.done;
  t.done = !was;
  try {
    const { data } = await api.patch<Todo>(`todos/${t.id}/`, { done: t.done });
    if (data.done) {
      items.value = items.value.filter((x) => x.id !== t.id);
      done.value.unshift(data);
    } else {
      done.value = done.value.filter((x) => x.id !== t.id);
      items.value.unshift(data);
    }
  } catch {
    t.done = was;
    toast.error("Couldn't update that to-do.");
  }
}

async function remove(t: Todo) {
  try {
    await api.delete(`todos/${t.id}/`);
    items.value = items.value.filter((x) => x.id !== t.id);
    done.value = done.value.filter((x) => x.id !== t.id);
  } catch {
    toast.error("Couldn't delete that to-do.");
  }
}

async function loadDone() {
  showDone.value = !showDone.value;
  if (showDone.value) done.value = (await api.get<Todo[]>("todos/", { params: { done: 1 } }).catch(() => ({ data: [] as Todo[] }))).data.slice(0, 20);
}

async function clearDone() {
  await api.post("todos/clear-done/").catch(() => toast.error("Couldn't clear finished to-dos."));
  done.value = [];
}

// keyboard reorder: Alt+↑ / Alt+↓ on a row
async function move(t: Todo, by: -1 | 1) {
  const i = items.value.indexOf(t), j = i + by;
  if (j < 0 || j >= items.value.length) return;
  const list = [...items.value];
  [list[i], list[j]] = [list[j]!, list[i]!];
  items.value = list;
  await api.post("todos/reorder/", { ids: list.map((x) => x.id) }).catch(() => {});
}
</script>

<template>
  <section class="panel" aria-labelledby="todo-title">
    <div class="panel-head">
      <h2 id="todo-title" class="panel-title">My to-dos</h2>
      <button type="button" class="panel-link" :aria-expanded="showDone" @click="loadDone">
        {{ showDone ? "Hide done" : "Done" }}
      </button>
    </div>
    <form class="flex items-center gap-2 px-5 pb-3" @submit.prevent="add">
      <label for="todo-new" class="sr-only">New to-do</label>
      <input id="todo-new" v-model="text" class="input min-w-0 flex-1" maxlength="300" placeholder="Add a to-do" autocomplete="off" />
      <button type="button" class="btn-ghost !px-2.5" :aria-pressed="showDue" title="Add a due date" @click="showDue = !showDue">
        <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></svg>
        <span class="sr-only">Due date</span>
      </button>
      <button class="btn-ink" :disabled="busy || !text.trim()">Add</button>
    </form>
    <div v-if="showDue" class="flex items-center gap-2 px-5 pb-3 text-sm">
      <label for="todo-due" class="ledger-label">Due</label>
      <input id="todo-due" v-model="due" type="date" class="input w-auto !py-1 text-sm" />
    </div>
    <p v-if="!items.length" class="px-5 py-4 text-sm text-ink/65">Only you see these.</p>
    <ul v-else class="max-h-80 overflow-y-auto pb-2">
      <li v-for="t in items" :key="t.id" class="group flex items-start gap-3 px-5 py-2.5"
        @keydown.alt.up.prevent="move(t, -1)" @keydown.alt.down.prevent="move(t, 1)">
        <input :id="`todo-${t.id}`" type="checkbox" class="mt-1 accent-flag" :checked="t.done" @change="toggle(t)" />
        <label :for="`todo-${t.id}`" class="min-w-0 flex-1 cursor-pointer text-sm text-ink">
          {{ t.text }}
          <span v-if="t.due_date" class="ml-1 text-xs" :class="overdue(t) ? 'text-rust' : 'text-ink/65'">
            {{ overdue(t) ? "Overdue · " : "" }}{{ dueLabel(t.due_date) }}
          </span>
        </label>
        <button type="button" class="text-ink/60 opacity-0 hover:text-rust [@media(hover:none)]:opacity-100 focus-visible:opacity-100 group-hover:opacity-100" :aria-label="`Delete ${t.text}`" @click="remove(t)">
          <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
        </button>
      </li>
    </ul>
    <div v-if="showDone" class="border-t border-ink/10 bg-panel/30">
      <p v-if="!done.length" class="px-5 py-3 text-xs text-ink/65">Nothing finished yet.</p>
      <ul v-else class="divide-y divide-ink/10">
        <li v-for="t in done" :key="t.id" class="flex items-center gap-3 px-5 py-2">
          <input :id="`todo-done-${t.id}`" type="checkbox" class="accent-flag" checked @change="toggle(t)" />
          <label :for="`todo-done-${t.id}`" class="min-w-0 flex-1 truncate text-sm text-ink/65 line-through">{{ t.text }}</label>
        </li>
      </ul>
      <div v-if="done.length" class="px-5 py-2 text-right">
        <button type="button" class="text-xs text-ink/65 hover:text-rust" @click="clearDone">Clear finished</button>
      </div>
    </div>
  </section>
</template>
