<script setup lang="ts">
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";
import SpinningGlobe from "../components/site/SpinningGlobe.vue";

// Rendered inside AppLayout for /app/* misses, standalone for everything else.
const route = useRoute();
const inApp = computed(() => route.path.startsWith("/app"));
</script>

<template>
  <div v-if="inApp" class="py-16">
    <h1 class="text-2xl font-bold tracking-tight sm:text-[28px]">We couldn't find that page</h1>
    <p class="mt-2 text-ink/70"><span class="break-all">{{ route.fullPath }}</span> doesn't exist, or it has moved.</p>
    <div class="mt-6 flex flex-wrap gap-3">
      <RouterLink to="/app" class="btn-primary">Back to dashboard</RouterLink>
      <button type="button" class="btn-ghost" @click="$router.back()">Go back</button>
    </div>
  </div>
  <main v-else class="relative grid min-h-dvh items-end overflow-hidden bg-[#0a1440] font-body text-white">
    <SpinningGlobe :x="0.5" :y="0.34" :r="0.24" />
    <div class="relative mx-auto grid max-w-xl justify-items-center gap-4 px-5 pb-[12vh] text-center">
      <h1 class="font-headline text-5xl leading-none font-bold tracking-tight text-balance sm:text-6xl">This page is off the map</h1>
      <p class="text-lg text-white/80"><span class="break-all">{{ route.fullPath }}</span> doesn't exist, or it has moved.</p>
      <div class="mt-3 flex flex-wrap justify-center gap-3">
        <RouterLink to="/" class="btn bg-white text-[#0a1440] hover:bg-white/90">Go to homepage</RouterLink>
        <button type="button" class="btn border border-white/40 hover:bg-white/10" @click="$router.back()">Go back</button>
      </div>
    </div>
  </main>
</template>
