<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { aiApi, errorText, renderAI, since, type Chat } from "./ai";

/** Floating assistant (bottom right). Answers from the workspace with the person's own permissions: the server
 *  runs Claude Haiku on the company's Claude subscription with read-only tools that call the API as them. */
const router = useRouter();
const STORE = "thimi.ai.chat";

const open = ref(false);
const chat = ref<Chat | null>(null);
const history = ref<Chat[] | null>(null);
const showHistory = ref(false);
const draft = ref("");
const error = ref("");
const sending = ref(false);
const scroller = ref<HTMLElement | null>(null);
const input = ref<HTMLTextAreaElement | null>(null);
let timer: number | undefined;

const running = computed(() => chat.value?.status === "running");
const SUGGESTIONS = [
  "How many leave days do I have left?",
  "What tasks are assigned to me this week?",
  "Who is on leave today?",
  "Summarise the latest notices",
];

function remember(id: number | null) {
  try {
    if (id) localStorage.setItem(STORE, String(id));
    else localStorage.removeItem(STORE);
  } catch {
    /* storage blocked */
  }
}

async function load(id: number) {
  try {
    chat.value = await aiApi.chat(id);
    remember(id);
    scrollDown();
    if (running.value) poll();
  } catch {
    chat.value = null;
    remember(null);
  }
}

async function toggle() {
  open.value = !open.value;
  if (!open.value) return;
  if (!chat.value) {
    const saved = Number(localStorage.getItem(STORE));
    if (saved) await load(saved);
  }
  await nextTick();
  input.value?.focus();
}

async function loadHistory() {
  showHistory.value = !showHistory.value;
  if (showHistory.value) history.value = await aiApi.chats().catch(() => []);
}

function fresh() {
  chat.value = null;
  showHistory.value = false;
  error.value = "";
  remember(null);
  nextTick(() => input.value?.focus());
}

async function remove(c: Chat) {
  await aiApi.deleteChat(c.id).catch(() => {});
  history.value = history.value?.filter((x) => x.id !== c.id) ?? null;
  if (chat.value?.id === c.id) fresh();
}

async function send(text = draft.value) {
  text = text.trim();
  if (!text || sending.value || running.value) return;
  error.value = "";
  sending.value = true;
  try {
    const id = chat.value?.id ?? (await aiApi.newChat()).id;
    draft.value = "";
    chat.value = await aiApi.send(id, text);
    remember(id);
    scrollDown();
    poll();
  } catch (e) {
    error.value = errorText(e, "Couldn't send. Try again.");
  } finally {
    sending.value = false;
  }
}

function poll() {
  window.clearTimeout(timer);
  timer = window.setTimeout(async () => {
    if (!chat.value) return;
    try {
      const lastLength = () => chat.value?.messages?.[chat.value.messages.length - 1]?.text.length ?? 0;
      const before = lastLength();
      chat.value = await aiApi.chat(chat.value.id);
      if (lastLength() !== before) scrollDown();
    } catch {
      /* keep polling */
    }
    if (running.value) poll();
  }, 700);
}

async function stop() {
  if (chat.value) await aiApi.stopChat(chat.value.id).catch(() => {});
}

function scrollDown() {
  nextTick(() => {
    const el = scroller.value;
    if (el) el.scrollTop = el.scrollHeight;
  });
}

function onKey(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send();
  }
}

/** Links to workspace pages navigate inside the app. */
function onClick(e: MouseEvent) {
  const a = (e.target as HTMLElement).closest("a");
  const href = a?.getAttribute("href");
  if (href?.startsWith("/app")) {
    e.preventDefault();
    router.push(href);
  }
}

function onEsc(e: KeyboardEvent) {
  if (e.key === "Escape" && open.value) open.value = false;
}
watch(open, (o) => (o ? document.addEventListener("keydown", onEsc) : document.removeEventListener("keydown", onEsc)));
onBeforeUnmount(() => {
  window.clearTimeout(timer);
  document.removeEventListener("keydown", onEsc);
});
</script>

<template>
  <div class="fixed right-4 bottom-20 z-40 flex flex-col items-end gap-3 lg:right-6 lg:bottom-6">
    <section
      v-if="open"
      id="ai-chat"
      role="dialog"
      aria-label="Claude assistant"
      class="rise flex h-[min(38rem,calc(100dvh-9rem))] w-[min(26rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-ink/10 bg-sheet shadow-2xl"
    >
      <header class="flex items-center gap-2 border-b border-ink/10 px-4 py-3">
        <span class="grid h-8 w-8 place-items-center rounded-full bg-flag/15 text-flag" aria-hidden="true">
          <svg viewBox="0 0 24 24" class="h-4 w-4" fill="currentColor"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z" /></svg>
        </span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-medium text-ink">{{ chat?.title || "Ask Claude" }}</p>
          <p class="text-[11px] text-ink/50">Answers only from what you can see</p>
        </div>
        <button type="button" class="rounded-lg p-1.5 text-ink/55 hover:bg-panel hover:text-ink" :aria-expanded="showHistory" aria-label="Past conversations" title="Past conversations" @click="loadHistory">
          <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2" /></svg>
        </button>
        <button type="button" class="rounded-lg p-1.5 text-ink/55 hover:bg-panel hover:text-ink" aria-label="New conversation" title="New conversation" @click="fresh">
          <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
        </button>
        <button type="button" class="rounded-lg p-1.5 text-ink/55 hover:bg-panel hover:text-ink" aria-label="Close" @click="open = false">
          <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
        </button>
      </header>

      <div v-if="showHistory" class="min-h-0 flex-1 overflow-y-auto p-2">
        <p v-if="history === null" class="p-4 text-center text-sm text-ink/50">Loading…</p>
        <p v-else-if="!history.length" class="p-4 text-center text-sm text-ink/50">No conversations yet.</p>
        <div v-for="c in history ?? []" :key="c.id" class="group flex items-center gap-2 rounded-lg px-3 py-2 hover:bg-panel">
          <button type="button" class="min-w-0 flex-1 text-left" @click="showHistory = false; load(c.id)">
            <span class="block truncate text-sm text-ink">{{ c.title || "Untitled" }}</span>
            <span class="text-[11px] text-ink/50">{{ since(c.updated_at) }}</span>
          </button>
          <button type="button" class="rounded p-1 text-ink/40 opacity-0 group-hover:opacity-100 hover:text-rust focus:opacity-100" :aria-label="`Delete ${c.title}`" @click="remove(c)">
            <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14" /></svg>
          </button>
        </div>
      </div>

      <div v-else ref="scroller" class="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite" @click="onClick">
        <div v-if="!chat?.messages?.length" class="pt-6 text-center">
          <p class="font-display text-lg text-ink">How can I help?</p>
          <p class="mx-auto mt-1 max-w-xs text-xs text-ink/55">I look things up in the workspace with your access: leave, attendance, projects, people, notices and more.</p>
          <div class="mt-4 flex flex-col gap-2">
            <button v-for="s in SUGGESTIONS" :key="s" type="button" class="rounded-xl border border-ink/10 px-3 py-2 text-left text-sm text-ink/75 hover:border-river/50 hover:text-ink" @click="send(s)">{{ s }}</button>
          </div>
        </div>
        <template v-for="m in chat?.messages ?? []" :key="m.id">
          <div v-if="m.role === 'user'" class="ml-10 rounded-2xl rounded-br-md bg-ink px-3.5 py-2 text-sm whitespace-pre-wrap text-paper">{{ m.text }}</div>
          <div v-else class="mr-6">
            <p v-if="m.tools.length" class="mb-1 text-[11px] text-ink/45">
              Looked up {{ [...new Set(m.tools)].map((t) => t.replace(/_/g, " ")).join(", ") }}
            </p>
            <div v-if="m.text" class="ai-md rounded-2xl rounded-bl-md bg-panel px-3.5 py-2 text-sm text-ink" v-html="renderAI(m.text)" />
            <div v-else-if="running" class="flex gap-1 rounded-2xl rounded-bl-md bg-panel px-3.5 py-3" aria-label="Claude is thinking">
              <span v-for="i in 3" :key="i" class="h-1.5 w-1.5 animate-pulse rounded-full bg-ink/40" :style="{ animationDelay: `${i * 150}ms` }" />
            </div>
          </div>
        </template>
        <p v-if="chat?.status === 'error' && chat.error" class="text-xs text-rust" role="alert">{{ chat.error }}</p>
      </div>

      <form v-if="!showHistory" class="border-t border-ink/10 p-3" @submit.prevent="send()">
        <p v-if="error" class="mb-2 text-xs text-rust" role="alert">{{ error }}</p>
        <div class="flex items-end gap-2">
          <label for="ai-chat-input" class="sr-only">Message Claude</label>
          <textarea
            id="ai-chat-input"
            ref="input"
            v-model="draft"
            rows="1"
            maxlength="8000"
            placeholder="Ask about your workspace…"
            class="input max-h-32 min-h-[2.5rem] flex-1 resize-none"
            @keydown="onKey"
          />
          <button v-if="running" type="button" class="btn-ghost btn-sm h-10" @click="stop">Stop</button>
          <button v-else type="submit" class="btn-ink btn-sm h-10" :disabled="!draft.trim() || sending">Send</button>
        </div>
      </form>
    </section>

    <button
      type="button"
      class="relative grid h-14 w-14 place-items-center rounded-full bg-ink text-paper shadow-xl transition-transform hover:scale-105 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-flag/40"
      :aria-expanded="open"
      aria-controls="ai-chat"
      :aria-label="open ? 'Close Claude' : 'Ask Claude'"
      @click="toggle"
    >
      <svg v-if="!open" viewBox="0 0 24 24" class="h-6 w-6" fill="currentColor" aria-hidden="true"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z" /></svg>
      <svg v-else viewBox="0 0 24 24" class="h-6 w-6" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
      <span v-if="running && !open" class="absolute -top-0.5 -right-0.5 h-3 w-3 animate-pulse rounded-full bg-flag" aria-hidden="true" />
    </button>
  </div>
</template>

<style scoped>
.ai-md :deep(p) { margin: 0.35rem 0; }
.ai-md :deep(p:first-child) { margin-top: 0; }
.ai-md :deep(p:last-child) { margin-bottom: 0; }
.ai-md :deep(ul), .ai-md :deep(ol) { margin: 0.35rem 0; padding-left: 1.1rem; }
.ai-md :deep(ul) { list-style: disc; }
.ai-md :deep(ol) { list-style: decimal; }
.ai-md :deep(a) { color: var(--color-river, currentColor); text-decoration: underline; }
.ai-md :deep(code) { font-size: 0.85em; background: rgb(0 0 0 / 0.06); padding: 0 0.25rem; border-radius: 0.25rem; }
.ai-md :deep(pre) { overflow-x: auto; background: rgb(0 0 0 / 0.06); padding: 0.5rem; border-radius: 0.5rem; }
.ai-md :deep(table) { font-size: 0.8rem; border-collapse: collapse; margin: 0.35rem 0; }
.ai-md :deep(th), .ai-md :deep(td) { border: 1px solid rgb(0 0 0 / 0.1); padding: 0.15rem 0.4rem; }
</style>
