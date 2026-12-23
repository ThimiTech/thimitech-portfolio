<script setup lang="ts">
// Title, one line of help, and the page's actions. The breadcrumb already says where you are.
defineProps<{ title: string; description?: string }>();
</script>

<template>
  <header class="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
    <div class="min-w-0">
      <h1 class="text-2xl leading-tight font-bold tracking-tight text-balance text-ink sm:text-[28px]">{{ title }}</h1>
      <p v-if="description" class="mt-1.5 max-w-[68ch] text-sm leading-relaxed text-pretty text-ink/70">{{ description }}</p>
    </div>
    <div v-if="$slots.actions" class="flex shrink-0 flex-wrap items-center gap-2">
      <slot name="actions" />
    </div>
  </header>
</template>
