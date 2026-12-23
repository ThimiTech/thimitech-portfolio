<script setup lang="ts">
import type { Role } from "@/stores/auth";
import { ROLE_LABEL } from "./org";

defineProps<{ role: Role }>();

</script>

<template>
  <span
    class="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs leading-5 font-semibold whitespace-nowrap"
    :class="
      role === 'guest'
        ? 'bg-ink/5 text-ink/70'
        : role === 'super_admin' || role === 'hr_admin'
          ? 'bg-flag/10 text-flag'
          : 'bg-ink/8 text-ink/75'
    "
  >
    {{ ROLE_LABEL[role] }}
  </span>
</template>
