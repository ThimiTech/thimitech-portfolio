import api from "@/api/api";

/** Server health (backend apps/server): services, sites, resources, Claude's footprint, the access list. */

export interface Pressure { avg10: number; avg60: number; avg300: number }
export interface Disk { mount: string; device: string; total: number; used: number; free: number }
export interface Host {
  cpu_pct: number;
  cpus: number;
  load: [number, number, number];
  uptime: number;
  memory: { total: number; available: number; used: number; cached: number; swap_total: number; swap_used: number };
  pressure: Record<"memory" | "cpu" | "io", { some?: Pressure; full?: Pressure }>;
  disks: Disk[];
}
export interface Unit {
  unit: string;
  description: string;
  state: string; // active | inactive | failed | activating | deactivating
  sub: string;
  enabled: string;
  result: string;
  pid: number | null;
  restarts: number;
  since: string | null;
  memory: number;
  tasks: number;
  cpu_pct: number | null;
  project: string;
  protected: boolean;
  own: boolean;
  can_reload: boolean;
}
export interface Proc { pid: number; name: string; memory: number; cpu_pct: number; unit: string; command: string; age: number | null }
export interface AISession {
  kind: "agent" | "chat";
  id: number;
  title: string;
  project: string;
  task_key: string | null;
  link: string | null;
  started_at: string | null;
  last_activity: string | null;
  pid: number | null;
  memory: number | null;
  tasks: number | null;
  limit: number | null;
  isolated: boolean;
  cpu_pct: number | null;
  oom_kills: number;
}
export interface Limits {
  memory_max_mb: number;
  run_memory_max_mb: number;
  cpu_weight: number;
  min_free_mb: number;
  max_parallel_runs: number;
  max_parallel_chats: number;
}
export interface AIReport {
  isolated: boolean;
  slice: string;
  memory: number;
  cpu_pct: number | null;
  oom_kills: number;
  sessions: AISession[];
  orphans: { scope: string; memory: number | null; tasks: number | null; cpu_pct: number | null }[];
  others: { pid: number; memory: number; tasks: number; cpu_pct: number | null; age: number | null; command: string }[];
  queued: number;
  waiting: number;
  memory_ok: boolean;
  deferred_at: string | null;
  limits: Limits;
}
export interface Action {
  id: number;
  unit: string;
  operation: string;
  succeeded: boolean;
  output: string;
  user_name: string | null;
  created_at: string;
}
export interface Live {
  available: boolean;
  systemd?: boolean;
  at: string;
  host: Host;
  services: Unit[];
  processes: Proc[];
  ai: AIReport;
  actions: Action[];
}
export interface Point {
  at: string;
  cpu_pct: number;
  load1: number;
  mem_total: number;
  mem_used: number;
  swap_used: number;
  disk_used: number;
  disk_total: number;
  mem_pressure: number;
  cpu_pressure: number;
  io_pressure: number;
  ai_mem: number;
  ai_cpu_pct: number;
  ai_running: number;
  unit?: [number, number | null] | null;
}
export interface DomainRow {
  host: string;
  ssl: boolean;
  configured: boolean;
  status: number | null;
  ms: number | null;
  cert_days: number | null;
  error: string;
  up: boolean | null;
  uptime_24h: number | null;
  uptime_7d: number | null;
  last_down: string | null;
  history: (0 | 1)[];
}
export interface DiskReport {
  disks: Disk[];
  scanning: boolean;
  scan: null | {
    at: string;
    seconds: number;
    requested_by: string | null;
    compared_to: string | null;
    rows: { path: string; bytes: number; project: string; change: number | null }[];
  };
}
export interface AccessList {
  people: { id: number; name: string; email: string; role: string; granted_by: string | null; since: string }[];
  can_manage: boolean;
  candidates?: { id: number; name: string; email: string; role: string }[];
}

export interface TrafficTotals {
  requests: number;
  api: number;
  s2xx: number;
  s3xx: number;
  s4xx: number;
  s5xx: number;
  bots: number;
  probes: number;
  nginx_errors: number;
  bytes_out: number;
  timed: number;
  time_ms: number;
  slow: number;
  error_rate: number | null;
  client_error_rate: number | null;
  avg_ms: number | null;
  visitors?: number | null;
}
export interface TrafficDomain extends TrafficTotals {
  host: string;
  configured: boolean;
  ssl: boolean;
  previous: number;
  visitors: number | null;
  up: boolean | null;
  status: number | null;
  ms: number | null;
  spark: number[];
  spark_errors: number[];
}
export interface TopRow { key: string; count: number }
export interface SlowRow extends TopRow { avg_ms: number; max_ms: number }
export interface TrafficPoint { at: string; requests: number; api: number; s4xx: number; s5xx: number }
export interface LogSource { path: string; kind: "access" | "error"; hosts: string[]; lines: number; has_host: boolean; has_timing: boolean; read_at: string | null }
export interface TrafficReport {
  hours: number;
  host: string | null;
  start: string;
  now: string;
  step: number;
  totals: TrafficTotals;
  previous: TrafficTotals;
  series: TrafficPoint[];
  domains: TrafficDomain[];
  top: Partial<Record<"paths" | "api" | "errors" | "ips" | "refs" | "agents" | "codes" | "probes" | "exposed" | "nginx" | "via", TopRow[]>> & { slow: SlowRow[] };
  sources: LogSource[];
  needs_host_format: boolean;
  has_timing: boolean;
  cloudflare_edge: number;
  ingested_at: string | null;
  first_data: string | null;
}
export interface ErrorGroup {
  unit: string;
  key: string;
  count: number;
  first: string | null;
  last: string | null;
  priority: number | null;
  sample: string;
  context: string[];
  project: string;
  spark: number[];
}
export interface ErrorReport {
  available: boolean;
  hours: number;
  unit?: string | null;
  scanned: number;
  truncated?: boolean;
  total: number;
  units: { unit: string; count: number; project: string }[];
  all_units?: string[];
  series: { at: string; count: number }[];
  groups: ErrorGroup[];
  nginx: { total: number; groups: { host: string; message: string; count: number }[] };
}

export const serverApi = {
  traffic: (hours: number, host?: string | null) =>
    api.get<TrafficReport>("server/traffic/", { params: { hours, ...(host != null ? { host } : {}) } }).then((r) => r.data),
  errors: (hours: number, unit?: string) =>
    api.get<ErrorReport>("server/errors/", { params: { hours, ...(unit ? { unit } : {}) } }).then((r) => r.data),
  live: () => api.get<Live>("server/live/").then((r) => r.data),
  history: (hours: number, unit?: string) =>
    api.get<{ hours: number; points: Point[] }>("server/history/", { params: { hours, ...(unit ? { unit } : {}) } }).then((r) => r.data),
  domains: (fresh = false) =>
    api.get<{ checked_at: string | null; domains: DomainRow[] }>("server/domains/", { params: fresh ? { fresh: 1 } : {} }).then((r) => r.data),
  disk: () => api.get<DiskReport>("server/disk/").then((r) => r.data),
  scanDisk: () => api.post("server/disk/scan/").then((r) => r.data),
  operate: (unit: string, operation: string) => api.post<Action>("server/operate/", { unit, operation }).then((r) => r.data),
  logs: (unit: string) => api.get<{ unit: string; text: string }>("server/logs/", { params: { unit } }).then((r) => r.data),
  limits: () => api.get<Limits>("server/ai-limits/").then((r) => r.data),
  setLimits: (data: Partial<Limits>) => api.patch<Limits>("server/ai-limits/", data).then((r) => r.data),
  killAI: (body: { kind: "agent" | "chat"; id: number } | { scope: string }) => api.post<Action>("server/ai-kill/", body).then((r) => r.data),
  access: () => api.get<AccessList>("server/access/").then((r) => r.data),
  grant: (user: number) => api.post("server/access/", { user }),
  revoke: (user: number) => api.delete(`server/access/${user}/`),
};

// ---------------------------------------------------------------- formatting

export function bytes(n: number | null | undefined, digits = 1): string {
  if (n == null) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = Math.abs(n);
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${n < 0 ? "−" : ""}${v.toFixed(i < 2 ? 0 : digits)} ${units[i]}`;
}

export function pct(n: number | null | undefined, digits = 0): string {
  return n == null ? "—" : `${n.toFixed(digits)}%`;
}

/** "3 d 4 h", "12 min", "40 s" */
export function span(seconds: number | null | undefined): string {
  if (seconds == null) return "—";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
  return `${Math.floor(s / 86400)} d ${Math.floor((s % 86400) / 3600)} h`;
}

export function ago(iso: string | null | undefined): string {
  if (!iso) return "—";
  return `${span((Date.now() - new Date(iso).getTime()) / 1000)} ago`;
}

/** Status words with a tone for StatusPill-like chips: never colour alone (the word is always shown). */
export type Tone = "good" | "warn" | "bad" | "idle";
export const TONE_CLASS: Record<Tone, string> = {
  good: "border-moss/30 bg-moss/10 text-moss",
  warn: "border-contour/40 bg-contour/12 text-contour-ink",
  bad: "border-rust/30 bg-rust/10 text-rust",
  idle: "border-ink/15 bg-ink/[0.04] text-ink/55",
};
export const TONE_DOT: Record<Tone, string> = { good: "bg-moss", warn: "bg-contour", bad: "bg-rust", idle: "bg-ink/30" };

export function unitTone(u: Unit): Tone {
  if (u.state === "failed") return "bad";
  if (u.state === "active") return u.restarts > 3 ? "warn" : "good";
  if (u.state === "activating" || u.state === "deactivating" || u.state === "reloading") return "warn";
  return "idle";
}
export function unitLabel(u: Unit): string {
  if (u.state === "active") return u.sub === "running" ? "Running" : u.sub === "exited" ? "Done" : "Active";
  if (u.state === "failed") return "Failed";
  if (u.state === "activating") return "Starting";
  if (u.state === "deactivating") return "Stopping";
  return "Stopped";
}

export function domainTone(d: DomainRow): Tone {
  if (d.up === null) return "idle";
  if (!d.up) return "bad";
  if ((d.cert_days != null && d.cert_days < 14) || (d.ms ?? 0) > 3000) return "warn";
  return "good";
}

/** 1234 -> "1,234", 12345 -> "12.3k", 1.2e6 -> "1.2M" */
export function count(n: number | null | undefined): string {
  if (n == null) return "—";
  if (Math.abs(n) < 10000) return Math.round(n).toLocaleString();
  if (Math.abs(n) < 1e6) return `${(n / 1000).toFixed(1)}k`;
  return `${(n / 1e6).toFixed(1)}M`;
}

/** Change against the previous window of the same length, as a signed percent; null when there's no base. */
export function change(now: number, before: number): number | null {
  if (!before) return null;
  return Math.round(((now - before) / before) * 100);
}

/** A domain's traffic health: 5xx share decides, a site that isn't answering is bad whatever its logs say. */
export function trafficTone(d: { up: boolean | null; error_rate: number | null; requests: number }): Tone {
  if (d.up === false) return "bad";
  if (d.error_rate != null && d.requests >= 20 && d.error_rate >= 5) return "bad";
  if (d.error_rate != null && d.requests >= 20 && d.error_rate >= 1) return "warn";
  return d.requests || d.up ? "good" : "idle";
}

/** The nginx log format that records the domain, response time and (behind Cloudflare) the visitor's address. */
export const LOG_FORMAT = `log_format thimi '$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent '
                 '"$http_referer" "$http_user_agent" host=$host rt=$request_time urt=$upstream_response_time '
                 'cip=$http_cf_connecting_ip';
access_log /var/log/nginx/access.log thimi;`;

/** A share of a whole, judged: under 75% fine, under 90% watch, else act. */
export function loadTone(fraction: number): Tone {
  return fraction >= 0.9 ? "bad" : fraction >= 0.75 ? "warn" : "good";
}
