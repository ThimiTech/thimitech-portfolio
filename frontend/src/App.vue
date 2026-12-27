<script setup lang="ts">
import { christmas, effects, newYear } from './components/winter/season'
import './assets/christmas.css'
import './assets/newyear.css'
const flakes = Array.from({ length: 54 }, () => ({
  left: Math.random() * 100 + '%',
  width: 2 + Math.random() * 3 + 'px',
  animationDuration: 8 + Math.random() * 14 + 's',
  animationDelay: -Math.random() * 24 + 's',
}))
const GOLD = ['#ffc94d', '#e8a92a', '#ff6b8a', '#c79bff']
const confetti = Array.from({ length: 22 }, (_, i) => ({
  left: Math.random() * 100 + '%',
  background: GOLD[i % GOLD.length],
  animationDuration: 13 + Math.random() * 14 + 's',
  animationDelay: -Math.random() * 27 + 's',
}))
</script>
<template>
  <RouterView />
  <div v-if="christmas && effects" class="snowfall" aria-hidden="true">
    <i v-for="(style, i) in flakes" :key="i" :style="style" />
  </div>
  <div v-if="newYear && effects" class="confetti" aria-hidden="true">
    <i v-for="(style, i) in confetti" :key="i" :style="style" />
  </div>
</template>
