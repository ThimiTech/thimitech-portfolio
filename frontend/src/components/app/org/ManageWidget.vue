<script setup lang="ts">
// Dashboard shortcuts for HR/admin: the everyday management jobs, one click each.
import { useAuth } from "@/stores/auth";

const { hasRole } = useAuth();
const LINKS = [
  { label: "Run payroll", to: "/app/finance?tab=payroll", finance: true },
  { label: "Attendance register", to: "/app/attendance?tab=register" },
  { label: "Add a holiday", to: "/app/calendar?view=holidays" },
  { label: "Leave balances", to: "/app/leave?tab=balances" },
  { label: "Add a person", to: "/app/people?new=1" },
  { label: "Post a notice", to: "/app/notices?new=1" },
].filter((l) => !l.finance || hasRole("finance"));
</script>

<template>
  <section class="rise panel" aria-labelledby="mw-title">
    <div class="panel-head">
      <h2 id="mw-title" class="font-display text-lg">Manage company</h2>
      <RouterLink to="/app/manage" class="font-mono text-[11px] uppercase tracking-[0.12em] text-river hover:text-flag">Everything →</RouterLink>
    </div>
    <ul class="grid grid-cols-2 gap-px bg-ink/10">
      <li v-for="l in LINKS" :key="l.to" class="bg-sheet">
        <RouterLink :to="l.to" class="block px-4 py-3 text-sm text-ink transition-colors hover:bg-panel/50 focus-visible:bg-panel/50 focus-visible:outline-none">{{ l.label }}</RouterLink>
      </li>
    </ul>
  </section>
</template>
