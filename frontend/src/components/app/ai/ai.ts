import DOMPurify from "dompurify";
import { marked } from "marked";
import api from "@/api/api";

/** Claude in the workspace (backend apps/ai): the chat assistant and Claude Code sessions on project tickets. */

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  tools: string[];
  created_at: string;
}
export interface Chat {
  id: number;
  title: string;
  status: "idle" | "running" | "error";
  error: string;
  created_at: string;
  updated_at: string;
  messages?: ChatMessage[];
}

export type RunStatus = "queued" | "running" | "waiting" | "completed" | "failed" | "stopped";
export interface Run {
  id: number;
  project: number;
  project_name: string;
  task: number | null;
  task_key: string | null;
  title: string;
  status: RunStatus;
  model: string;
  triggered_by: number | null;
  triggered_by_name: string | null;
  question: string;
  task_finished: boolean;
  result: string;
  error: string;
  cost_usd: string | null;
  turns: number;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  updated_at: string;
  link: string | null;
  session_id: string;
  cwd: string;
}
export type EventKind = "prompt" | "message" | "text" | "tool" | "tool_result" | "question" | "status" | "result" | "error";
export interface RunEvent {
  id: number;
  kind: EventKind;
  text: string;
  data: { name?: string; input?: string; is_error?: boolean };
  author_name: string | null;
  delivered: boolean;
  created_at: string;
}
export interface RunDetail extends Run {
  events: RunEvent[];
  can_act: boolean;
}

export interface ProjectAgent {
  project: number;
  project_name: string;
  project_key: string;
  enabled: boolean;
  repo_path: string;
  model: string;
  permission_mode: "acceptEdits" | "auto";
  allowed_tools: string;
  instructions: string;
  finish_status: "done" | "review";
  auto_start: boolean;
  updated_by_name: string | null;
  updated_at: string | null;
  can_edit: boolean;
  can_admin: boolean;
  active_runs: number;
}

export interface UsageWindow {
  utilization?: number;
  resetsAt?: number;
  status?: string;
}
export interface Overview {
  agent: { id: number; name: string; email: string; clearance: number; projects: { id: number; name: string; key: string }[] };
  cli: {
    installed: boolean;
    version: string;
    logged_in: boolean;
    subscription: string;
    uses_subscription: boolean;
    error: string;
    auth_method?: string;
    email?: string;
    org?: string;
    login_expires_at?: string | null;
  };
  usage: {
    status?: string;
    resetsAt?: number;
    rateLimitType?: string;
    unifiedWindows?: Record<string, UsageWindow>;
  };
  usage_at: string | null;
  models: { chat: string; agent: string; max_parallel_runs: number };
  counts: { running: number; queued: number; waiting: number; today: number; completed: number; failed: number };
}

export interface AccessRow {
  id: number;
  name: string;
  email: string;
  role: string;
  chat: boolean;
  agent: boolean;
  always: boolean;
}

export interface TaskAI {
  enabled: boolean;
  can_start: boolean;
  can_see: boolean;
  agent_id: number | null;
  runs: Run[];
}

export const STATUS_LABEL: Record<RunStatus, string> = {
  queued: "Queued",
  running: "Working",
  waiting: "Waiting for an answer",
  completed: "Completed",
  failed: "Failed",
  stopped: "Stopped",
};
/** StatusPill keys: moss good, contour waiting, rust bad, sky info. */
export const STATUS_TONE: Record<RunStatus, string> = {
  queued: "pending",
  running: "in_progress",
  waiting: "review",
  completed: "done",
  failed: "rejected",
  stopped: "cancelled",
};
export const LIVE: RunStatus[] = ["queued", "running"];

export const MODELS = [
  { id: "", label: "Plan default" },
  { id: "claude-opus-5-5", label: "Claude Opus 5.5" },
  { id: "claude-sonnet-5-5", label: "Claude Sonnet 5.5" },
  { id: "claude-haiku-5-5", label: "Claude Haiku 5.5" },
];

export const aiApi = {
  chats: () => api.get<Chat[]>("ai/chats/").then((r) => r.data),
  chat: (id: number) => api.get<Chat>(`ai/chats/${id}/`).then((r) => r.data),
  newChat: () => api.post<Chat>("ai/chats/", {}).then((r) => r.data),
  send: (id: number, text: string) => api.post<Chat>(`ai/chats/${id}/send/`, { text }).then((r) => r.data),
  stopChat: (id: number) => api.post(`ai/chats/${id}/stop/`),
  deleteChat: (id: number) => api.delete(`ai/chats/${id}/`),

  overview: () => api.get<Overview>("ai/overview/").then((r) => r.data),
  runs: (params: Record<string, string> = {}) => api.get<Run[]>("ai/runs/", { params }).then((r) => r.data),
  run: (id: number, after = 0) => api.get<RunDetail>(`ai/runs/${id}/`, { params: after ? { after } : {} }).then((r) => r.data),
  start: (body: { task?: number; project?: number; prompt?: string }) => api.post<Run>("ai/runs/", body).then((r) => r.data),
  message: (id: number, text: string) => api.post<Run>(`ai/runs/${id}/message/`, { text }).then((r) => r.data),
  stop: (id: number) => api.post<Run>(`ai/runs/${id}/stop/`).then((r) => r.data),

  projects: () => api.get<ProjectAgent[]>("ai/projects/").then((r) => r.data),
  saveProject: (id: number, body: Partial<ProjectAgent>) => api.patch<ProjectAgent>(`ai/projects/${id}/`, body).then((r) => r.data),

  access: () => api.get<AccessRow[]>("ai/access/").then((r) => r.data),
  setAccess: (id: number, body: { chat?: boolean; agent?: boolean }) => api.patch(`ai/access/${id}/`, body),
  settings: () => api.get<{ chat_model: string; agent_model: string; max_parallel_runs: number; agent_clearance: number }>("ai/settings/").then((r) => r.data),
  saveSettings: (body: Record<string, unknown>) => api.patch("ai/settings/", body).then((r) => r.data),

  task: (id: number) => api.get<TaskAI>(`ai/tasks/${id}/`).then((r) => r.data),
};

/** First error message out of a DRF error response. */
export function errorText(e: unknown, fallback = "Something went wrong."): string {
  const data = (e as { response?: { data?: unknown } })?.response?.data;
  if (typeof data === "string") return data.slice(0, 300) || fallback;
  if (Array.isArray(data)) return String(data[0] ?? fallback);
  if (data && typeof data === "object") {
    const first = Object.values(data as Record<string, unknown>)[0];
    return Array.isArray(first) ? String(first[0]) : String(first ?? fallback);
  }
  return fallback;
}

export function since(iso: string | null): string {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function duration(a: string | null, b: string | null): string {
  if (!a) return "";
  const s = Math.max(0, ((b ? new Date(b).getTime() : Date.now()) - new Date(a).getTime()) / 1000);
  if (s < 60) return `${Math.round(s)} s`;
  if (s < 3600) return `${Math.round(s / 60)} min`;
  return `${(s / 3600).toFixed(1)} h`;
}

/** Markdown from Claude, without anything that loads by itself (images, media, frames, styles): text it read in
 *  the workspace must never be able to make the browser send data to another site. Links still need a click. */
export function renderAI(text: string): string {
  return DOMPurify.sanitize(marked.parse(text, { async: false, gfm: true, breaks: true }), {
    FORBID_TAGS: ["img", "image", "video", "audio", "source", "picture", "iframe", "object", "embed", "svg", "style", "form", "input"],
    FORBID_ATTR: ["style", "srcset", "background", "poster"],
  });
}
