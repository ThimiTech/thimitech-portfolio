<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../api/api'
import PublicPage from '../components/site/PublicPage.vue'
import ProjectCover from '../components/ProjectCover.vue'
export interface CaseCard {
  slug: string
  name: string
  key: string
  tagline: string
  cover: string | null
  tech: string[]
  health: string
  start_date: string | null
  due_date: string | null
  published_at: string | null
}
const cases = ref<CaseCard[]>([])
const loading = ref(true)
const error = ref(false)
async function load() {
  loading.value = true
  error.value = false
  try {
    cases.value = (await api.get<CaseCard[]>('pm/public/')).data
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}
onMounted(() => {
  document.title = 'Our work · Thimi Tech'
  load()
})
</script>
<template>
  <PublicPage>
    <div class="wrap">
      <h1 class="page-title">What we build, and how it went.</h1>
      <p class="intro lead">Live projects from our delivery team: the problem, the approach and where each one stands today.</p>
      <div v-if="loading" class="grid" aria-busy="true" aria-label="Loading projects">
        <div v-for="i in 4" :key="i" class="cover motion-safe:animate-pulse" />
      </div>
      <div v-else-if="error" class="state" role="alert">
        <p class="intro">Could not load projects.</p>
        <button type="button" class="btn" @click="load">Try again</button>
      </div>
      <p v-else-if="!cases.length" class="intro state">Case studies are on their way.</p>
      <div v-else class="grid">
        <RouterLink v-for="(c, i) in cases" :key="c.slug" :to="`/work/${c.slug}`" class="case">
          <div class="cover">
            <img v-if="c.cover" :src="c.cover" :alt="''" loading="lazy" />
            <ProjectCover v-else :variant="i % 4" />
          </div>
          <h2>{{ c.name }}</h2>
          <p v-if="c.tagline">{{ c.tagline }}</p>
          <p v-if="c.tech.length" class="tech">{{ c.tech.slice(0, 5).join(', ') }}</p>
        </RouterLink>
      </div>
    </div>
  </PublicPage>
</template>

<style scoped>
.page-title {
  max-width: 11em;
}
.lead {
  margin-top: 22px;
}
.state {
  display: grid;
  justify-items: start;
  gap: 18px;
  margin-top: 56px;
}
.grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: clamp(36px, 5vw, 72px) clamp(20px, 3vw, 40px);
  margin-top: clamp(40px, 5vw, 72px);
}
/* The newest project leads; the rest sit two to a row. */
.case:first-child:nth-last-child(odd) {
  grid-column: 1 / -1;
}
.case:first-child:nth-last-child(odd) .cover {
  aspect-ratio: 21 / 9;
}
.case {
  color: var(--fg);
  text-decoration: none;
}
.cover {
  aspect-ratio: 4 / 3;
  overflow: hidden;
  border-radius: 16px;
  background: var(--line);
}
.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
h2 {
  margin: 20px 0 0;
  font-size: clamp(26px, 2.4vw, 36px);
  line-height: 1.1;
}
.case:hover h2 {
  text-decoration: underline;
  text-decoration-thickness: 2px;
  text-underline-offset: 0.16em;
}
.case p {
  max-width: 56ch;
  margin: 8px 0 0;
  font-size: 17px;
  line-height: 1.55;
  color: var(--dim);
}
.case .tech {
  font-size: 15px;
}
@media (max-width: 700px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .case:first-child:nth-last-child(odd) .cover {
    aspect-ratio: 4 / 3;
  }
}
</style>
