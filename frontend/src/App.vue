<script setup lang="ts">
import { christmas, snow } from './components/winter/season'
import './assets/christmas.css'
const flakes = Array.from({ length: 54 }, () => ({
  left: Math.random() * 100 + '%',
  width: 2 + Math.random() * 3 + 'px',
  animationDuration: 8 + Math.random() * 14 + 's',
  animationDelay: -Math.random() * 24 + 's',
}))
</script>
<template>
  <RouterView />
  <div v-if="christmas && snow" class="snowfall" aria-hidden="true">
    <i v-for="(style, i) in flakes" :key="i" :style="style" />
  </div>
</template>
