<script setup lang="ts">
/** Every public page except the landing: the same header and footer around one main column, in daylight. */
import '../../assets/site.css'
import SiteBar from './SiteBar.vue'
import DescentFooter from '../descent/DescentFooter.vue'
</script>

<template>
  <div class="descent is-day">
    <a href="#main-content" class="skip">Skip to content</a>
    <SiteBar />
    <main id="main-content" class="public-main"><slot /></main>
    <DescentFooter />
  </div>
</template>

<style scoped>
.public-main {
  min-height: 72svh;
  padding-block: clamp(116px, 11vw, 168px) clamp(72px, 8vw, 128px);
}
</style>
