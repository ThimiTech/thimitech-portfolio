<script setup lang="ts">
defineProps<{ title: string; hint?: string }>();
</script>

<template>
  <div class="flex flex-col items-center px-6 py-10 text-center">
    <p class="font-semibold text-ink">{{ title }}</p>
    <p v-if="hint" class="mt-1 max-w-[46ch] text-sm text-pretty text-ink/70">{{ hint }}</p>
    <div v-if="$slots.default" class="mt-4"><slot /></div>
  </div>
</template>
