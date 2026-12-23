<script setup lang="ts">
// One place for HR/admin to run the company: every management task, what's waiting, and quick actions.
// Each card opens the screen that does the job, so nothing here needs the Django admin.
import { computed, onMounted, ref } from "vue";
import api from "@/api/api";
import { useAuth } from "@/stores/auth";
import PageHeader from "../../components/app/ui/PageHeader.vue";
import { ICONS } from "../../components/app/nav";

type Counts = Record<string, number>;
const { hasRole } = useAuth();
const counts = ref<Counts>({});
onMounted(() => api.get<Counts>("nav-counts/").then((r) => (counts.value = r.data)).catch(() => {}));

interface Task { label: string; hint: string; to: string; count?: string; minRole?: "super_admin" | "finance" | "server" }
interface Area { title: string; icon: keyof typeof ICONS; tasks: Task[] }
const AREAS: Area[] = [
  {
    title: "People", icon: "people", tasks: [
      { label: "Add a person", hint: "Create an account, set role, department and join date", to: "/app/people?new=1" },
      { label: "People, roles & access", hint: "Edit profiles, roles, reset passwords, deactivate", to: "/app/people" },
      { label: "Departments & work hours", hint: "Structure, managers, office hours, weekend, late grace", to: "/app/organization" },
      { label: "Hiring pipeline", hint: "Applications, postings, hire into the team", to: "/app/hiring", count: "new_applications" },
      { label: "Onboarding checklist", hint: "Steps every new hire gets", to: "/app/hiring?tab=onboarding" },
    ],
  },
  {
    title: "Time", icon: "attendance", tasks: [
      { label: "Attendance register", hint: "Everyone's month; click any day to add or fix a record", to: "/app/attendance?tab=register" },
      { label: "Attendance corrections", hint: "Missed check-ins people asked to fix", to: "/app/attendance?tab=corrections", count: "attendance_corrections" },
      { label: "Holidays", hint: "Add, edit or remove public and company holidays", to: "/app/calendar?view=holidays" },
      { label: "Leave approvals", hint: "Requests waiting for a decision", to: "/app/leave?tab=approvals", count: "leave_approvals" },
      { label: "Leave balances", hint: "Add or take off days for anyone", to: "/app/leave?tab=balances" },
      { label: "Leave types & quotas", hint: "Annual, sick, unpaid… and yearly allowances", to: "/app/leave?tab=types" },
    ],
  },
  {
    title: "Money", icon: "finance", tasks: [
      { label: "Run payroll", hint: "Generate from attendance, edit any amount, issue, reopen", to: "/app/finance?tab=payroll", minRole: "finance" },
      { label: "Salary structures", hint: "Basic, allowances, SSF, bank details", to: "/app/finance?tab=payroll", minRole: "finance" },
      { label: "Staff claims", hint: "Approve and reimburse", to: "/app/finance?tab=claims", minRole: "finance" },
      { label: "VAT bills", hint: "Review staff bills, purchase & sales registers", to: "/app/finance?tab=bills&status=submitted", count: "bills_to_review", minRole: "finance" },
      { label: "Bank & cash", hint: "Ledger lines to review, statements", to: "/app/finance?tab=ledger", count: "finance_review", minRole: "finance" },
      { label: "Reports for the CA", hint: "Exports and the audit pack", to: "/app/finance?tab=reports", minRole: "finance" },
    ],
  },
  {
    title: "Office", icon: "inventory", tasks: [
      { label: "Resource requests", hint: "Monitors, desks, water… approve and fulfil", to: "/app/inventory?tab=Requests", count: "resource_requests" },
      { label: "Asset register", hint: "Equipment with photos, assign and return", to: "/app/inventory" },
      { label: "Post a notice", hint: "Announcements to everyone or a department", to: "/app/notices?new=1" },
      { label: "Company drive", hint: "Documents, folders, share links, access levels", to: "/app/drive" },
    ],
  },
  {
    title: "Public face", icon: "website", tasks: [
      { label: "Website services", hint: "What the public site lists, in order", to: "/app/website" },
      { label: "Company profile & founder's note", hint: "Logo, about, socials", to: "/app/organization" },
      { label: "Contact-form inquiries", hint: "Messages from the website", to: "/app/inquiries", count: "new_inquiries" },
    ],
  },
  {
    title: "Oversight", icon: "monitoring", tasks: [
      { label: "Monitoring", hint: "Headcount, attendance trends, leave liability, project health", to: "/app/monitoring", minRole: "super_admin" },
      { label: "Audit trail", hint: "Who changed what, and when", to: "/app/audit", minRole: "super_admin" },
      { label: "Server health", hint: "Services, sites, memory, disk, Claude's footprint", to: "/app/server", count: "server_alerts", minRole: "server" },
      { label: "Server access", hint: "Who may see and operate the server", to: "/app/server?tab=access", minRole: "super_admin" },
    ],
  },
  {
    title: "Claude AI", icon: "ai", tasks: [
      { label: "Who gets Claude", hint: "Turn the assistant and Claude sessions on per person", to: "/app/ai?tab=access", minRole: "super_admin" },
      { label: "Projects Claude works on", hint: "Server path, model, instructions, permissions", to: "/app/ai?tab=projects", minRole: "super_admin" },
      { label: "Subscription & sessions", hint: "Login status, usage limits, live and past sessions", to: "/app/ai", minRole: "super_admin" },
    ],
  },
];
const areas = computed(() =>
  AREAS.map((a) => ({ ...a, tasks: a.tasks.filter((t) => !t.minRole || hasRole(t.minRole)) })).filter((a) => a.tasks.length),
);
const waiting = computed(() => AREAS.flatMap((a) => a.tasks).filter((t) => t.count && (counts.value[t.count] ?? 0) > 0 && (!t.minRole || hasRole(t.minRole))));
</script>

<template>
  <div class="grid grid-cols-1 gap-8">
    <PageHeader title="Manage company" description="Everything you can change about the company, in one place. Each card opens the screen that does it." />

    <section v-if="waiting.length" class="panel px-5 py-4" aria-labelledby="mg-wait">
      <h2 id="mg-wait" class="ledger-label mb-3">Waiting on you</h2>
      <ul class="flex flex-wrap gap-2">
        <li v-for="t in waiting" :key="t.label">
          <RouterLink :to="t.to" class="inline-flex items-center gap-2 rounded-full border border-ink/15 py-1 pr-3 pl-1 text-sm hover:border-flag/50 hover:bg-panel">
            <span class="readout min-w-6 rounded-full bg-flag px-1.5 text-center text-xs leading-6 text-on-accent">{{ counts[t.count!] }}</span>{{ t.label }}
          </RouterLink>
        </li>
      </ul>
    </section>

    <section v-for="a in areas" :key="a.title" :aria-labelledby="`mg-${a.title}`">
      <h2 :id="`mg-${a.title}`" class="mb-3 flex items-center gap-2 text-lg font-semibold">
        <svg viewBox="0 0 24 24" class="h-5 w-5 text-river" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="ICONS[a.icon]" /></svg>
        {{ a.title }}
      </h2>
      <ul class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <li v-for="t in a.tasks" :key="t.label">
          <RouterLink :to="t.to" class="panel flex h-full items-start gap-3 p-4 transition-colors hover:border-river/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flag/40">
            <span class="min-w-0 flex-1">
              <span class="block font-medium text-ink">{{ t.label }}</span>
              <span class="mt-0.5 block text-sm text-ink/70">{{ t.hint }}</span>
            </span>
            <span v-if="t.count && counts[t.count]" class="readout shrink-0 rounded-full bg-flag px-2 text-xs leading-6 text-on-accent" :aria-label="`${counts[t.count]} waiting`">{{ counts[t.count] }}</span>
            <svg v-else viewBox="0 0 24 24" class="h-4 w-4 shrink-0 text-ink/30" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
          </RouterLink>
        </li>
      </ul>
    </section>
  </div>
</template>
