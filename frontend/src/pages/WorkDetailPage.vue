<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api/api'
import PublicPage from '../components/site/PublicPage.vue'
import ProjectCover from '../components/ProjectCover.vue'
import MarkdownView from '../components/app/pm/MarkdownView.vue'
import { dateLabel, fileSize, linkLabel } from '../components/app/pm/pm'
import type { CaseCard } from './WorkPage.vue'
interface CaseStudy extends CaseCard {
  sections: string[]
  story?: string
  progress?: { total: number; done: number; percent: number }
  milestones?: { title: string; due_date: string; completed: boolean }[]
  team?: { name: string; role: string; lead: boolean }[]
  links?: { title: string; kind: string; url: string }[]
  gallery?: { id: number; title: string; description: string; url: string }[]
  documents?: { id: number; title: string; extension: string; size: number; url: string }[]
}
const route = useRoute()
const data = ref<CaseStudy | null>(null)
const loading = ref(true)
const missing = ref(false)
const lightbox = ref<number | null>(null)
const shot = computed(() => (lightbox.value === null ? null : data.value?.gallery?.[lightbox.value]))
async function load() {
  loading.value = true
  missing.value = false
  try {
    data.value = (await api.get<CaseStudy>(`pm/public/${route.params.slug}/`)).data
    document.title = `${data.value.name} · Thimi Tech`
  } catch {
    missing.value = true
  } finally {
    loading.value = false
  }
}
const closer = ref<HTMLButtonElement | null>(null)
watch(shot, (s, was) => s && !was && nextTick(() => closer.value?.focus()))
function onKey(e: KeyboardEvent) {
  const n = data.value?.gallery?.length || 0
  const i = lightbox.value
  if (i === null || !n) return
  if (e.key === 'Escape') lightbox.value = null
  if (e.key === 'ArrowRight') lightbox.value = (i + 1) % n
  if (e.key === 'ArrowLeft') lightbox.value = (i - 1 + n) % n
}
watch(() => route.params.slug, load)
onMounted(load)
</script>
<template>
  <PublicPage>
    <div class="wrap" @keydown="onKey">
      <RouterLink to="/work" class="link">All case studies</RouterLink>
      <div v-if="loading" class="loading motion-safe:animate-pulse" aria-busy="true" aria-label="Loading project" />
      <div v-else-if="missing || !data" class="missing">
        <h1 class="page-title">This project isn’t public.</h1>
        <p class="intro">It may have been unpublished. Take a look at our other work.</p>
        <RouterLink to="/work" class="btn btn-solid">See all projects</RouterLink>
      </div>
      <article v-else>
        <h1 class="page-title">{{ data.name }}</h1>
        <p v-if="data.tagline" class="intro tagline">{{ data.tagline }}</p>
        <div class="cover">
          <img v-if="data.cover" :src="data.cover" :alt="data.name" />
          <ProjectCover v-else :variant="data.name.length % 4" />
        </div>

        <div class="body">
          <div class="main">
            <section v-if="data.story" class="story">
              <MarkdownView :source="data.story" />
            </section>
            <section v-if="data.gallery?.length" class="gallery">
              <h2>Gallery</h2>
              <div>
                <button v-for="(g, i) in data.gallery" :key="g.id" type="button" :aria-label="`View ${g.title}`" @click="lightbox = i">
                  <img :src="g.url" :alt="g.title" loading="lazy" />
                </button>
              </div>
            </section>
          </div>

          <aside>
            <section v-if="data.progress">
              <h2>Progress</h2>
              <p class="progress">
                <span class="track"><span :style="{ width: `${data.progress.percent}%` }" /></span>
                {{ data.progress.percent }}%
              </p>
              <p v-if="data.start_date" class="sub">Started {{ dateLabel(data.start_date) }}</p>
            </section>
            <section v-if="data.tech.length">
              <h2>Built with</h2>
              <p>{{ data.tech.join(', ') }}</p>
            </section>
            <section v-if="data.milestones?.length">
              <h2>Milestones</h2>
              <ul>
                <li v-for="m in data.milestones" :key="m.title + m.due_date" class="milestone">
                  <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" :class="{ done: m.completed }"><circle cx="10" cy="10" r="8.2" /><path v-if="m.completed" d="m6.4 10.2 2.5 2.5 4.8-5.2" /></svg>
                  <span>{{ m.title }}<span class="sub">{{ m.completed ? 'Done' : 'Planned' }}, {{ dateLabel(m.due_date) }}</span></span>
                </li>
              </ul>
            </section>
            <section v-if="data.team?.length">
              <h2>Team</h2>
              <ul>
                <li v-for="p in data.team" :key="p.name">
                  {{ p.name }}<span v-if="p.lead || p.role" class="sub">{{ [p.lead && 'Project lead', p.role].filter(Boolean).join(', ') }}</span>
                </li>
              </ul>
            </section>
            <section v-if="data.links?.length">
              <h2>Links</h2>
              <ul>
                <li v-for="l in data.links" :key="l.url">
                  <a :href="l.url" target="_blank" rel="noopener noreferrer" class="link">{{ l.title }}<span class="sr-only"> (opens in a new tab)</span></a>
                  <span class="sub">{{ linkLabel(l.kind) }}</span>
                </li>
              </ul>
            </section>
            <section v-if="data.documents?.length">
              <h2>Downloads</h2>
              <ul>
                <li v-for="d in data.documents" :key="d.id">
                  <a :href="`${d.url}?download=1`" class="link">{{ d.title }}</a>
                  <span class="sub">{{ d.extension.toUpperCase() }}, {{ fileSize(d.size) }}</span>
                </li>
              </ul>
            </section>
            <RouterLink to="/#contact" class="btn btn-solid">Start a project like this</RouterLink>
          </aside>
        </div>
      </article>

      <div v-if="shot" class="lightbox" role="dialog" aria-modal="true" :aria-label="shot.title" @click.self="lightbox = null">
        <figure>
          <img :src="shot.url" :alt="shot.title" />
          <figcaption>{{ shot.title }}<template v-if="shot.description">. {{ shot.description }}</template></figcaption>
        </figure>
        <button ref="closer" type="button" class="close" aria-label="Close" @click="lightbox = null">
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
        </button>
      </div>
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
  margin-top: 18px;
}
.tagline {
  margin-top: 18px;
  font-size: clamp(19px, 1.7vw, 24px);
  line-height: 1.45;
}
.cover {
  aspect-ratio: 21 / 9;
  margin-top: clamp(32px, 4vw, 56px);
  overflow: hidden;
  border-radius: 16px;
  background: var(--line);
}
.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.body {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: clamp(40px, 7vw, 112px);
  margin-top: clamp(40px, 5vw, 72px);
}
.main {
  min-width: 0;
}
.story {
  max-width: 68ch;
  font-size: 18px;
}
.gallery {
  margin-top: 56px;
}
.gallery h2 {
  margin: 0;
  font-size: 30px;
}
.gallery > div {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
  margin-top: 20px;
}
.gallery button {
  aspect-ratio: 4 / 3;
  padding: 0;
  overflow: hidden;
  border: 0;
  border-radius: 12px;
  background: var(--line);
  cursor: zoom-in;
}
.gallery img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
aside {
  display: grid;
  align-content: start;
  gap: 32px;
}
aside h2 {
  margin: 0 0 10px;
  font-family: var(--font-body);
  font-size: 17px;
  line-height: 1.3;
  letter-spacing: 0;
}
aside p,
aside ul {
  margin: 0;
  padding: 0;
  line-height: 1.5;
  list-style: none;
}
aside li + li {
  margin-top: 12px;
}
.sub {
  display: block;
  font-size: 15px;
  color: var(--dim);
}
.progress {
  display: flex;
  align-items: center;
  gap: 12px;
  font-weight: 600;
}
.track {
  flex: 1;
  height: 8px;
  overflow: hidden;
  border-radius: 8px;
  background: var(--line);
}
.track span {
  display: block;
  height: 100%;
  background: var(--action);
}
.progress + .sub {
  margin-top: 8px;
}
.milestone {
  display: flex;
  gap: 10px;
}
.milestone svg {
  flex: none;
  margin-top: 2px;
  fill: none;
  stroke: var(--line-strong);
  stroke-width: 1.8;
}
.milestone svg.done circle {
  fill: var(--action);
  stroke: var(--action);
}
.milestone svg.done path {
  stroke: #fff;
}
.lightbox {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgb(10 20 64 / 0.94);
  color: #fff;
}
.lightbox figure {
  margin: 0;
}
.lightbox img {
  max-width: min(100%, 1100px);
  max-height: 80svh;
  border-radius: 8px;
}
.lightbox figcaption {
  margin-top: 12px;
  text-align: center;
}
.close {
  position: absolute;
  top: 16px;
  right: 16px;
  display: grid;
  width: 48px;
  height: 48px;
  place-items: center;
  border: 0;
  border-radius: 10px;
  background: none;
  color: #fff;
  cursor: pointer;
}
.descent .close:focus-visible {
  outline-color: #fff;
}
@media (max-width: 900px) {
  .body {
    grid-template-columns: minmax(0, 1fr);
  }
  .cover {
    aspect-ratio: 3 / 2;
  }
}
</style>
