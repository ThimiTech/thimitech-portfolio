<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api/api'
import PublicPage from '../components/site/PublicPage.vue'
import ProjectCover from '../components/ProjectCover.vue'
interface PortfolioProject {
  id: number
  name: string
  subtitle: string
  description: string
  image: string | null
  url: string
}
const route = useRoute()
const project = ref<PortfolioProject | null>(null)
const loading = ref(true)
const error = ref(false)
const imageFailed = ref(false)
const externalUrl = computed(() =>
  /^https?:\/\//.test(project.value?.url || '') ? project.value!.url : null,
)
async function load() {
  loading.value = true
  error.value = false
  try {
    project.value = (await api.get<PortfolioProject>('projects/' + route.params.id + '/')).data
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}
onMounted(load)
</script>
<template>
  <PublicPage>
    <div class="wrap">
      <RouterLink to="/#projects" class="link">Back to our work</RouterLink>
      <div v-if="loading" class="loading motion-safe:animate-pulse" aria-busy="true" aria-label="Loading project" />
      <div v-else-if="error || !project" class="missing">
        <h1 class="page-title">This project is unavailable.</h1>
        <p class="intro">Try again or return to our other work.</p>
        <button type="button" class="btn" @click="load">Try again</button>
      </div>
      <article v-else>
        <h1 class="page-title">{{ project.name }}</h1>
        <p v-if="project.subtitle" class="intro">{{ project.subtitle }}</p>
        <div class="body">
          <div class="cover">
            <img v-if="project.image && !imageFailed" :src="project.image" :alt="project.name" @error="imageFailed = true" />
            <ProjectCover v-else :variant="(project.id - 1) % 4" />
          </div>
          <div>
            <h2>The project</h2>
            <p class="intro text">{{ project.description }}</p>
            <a v-if="externalUrl" :href="externalUrl" target="_blank" rel="noopener noreferrer" class="btn btn-solid">Visit the project<span class="sr-only"> (opens in a new tab)</span></a>
            <RouterLink v-else to="/#contact" class="btn btn-solid">Discuss a similar project</RouterLink>
          </div>
        </div>
      </article>
    </div>
  </PublicPage>
</template>

<style scoped>
.loading {
  height: 60svh;
  margin-top: 28px;
  border-radius: 16px;
  background: var(--line);
}
.missing {
  display: grid;
  justify-items: start;
  gap: 20px;
  margin-top: 28px;
}
.page-title {
  margin: 18px 0;
}
.body {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
  align-items: start;
  gap: clamp(28px, 4vw, 64px);
  margin-top: clamp(28px, 4vw, 56px);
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
  margin: 0;
  font-size: 30px;
}
.text {
  margin: 14px 0 28px;
  white-space: pre-wrap;
}
@media (max-width: 800px) {
  .body {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
