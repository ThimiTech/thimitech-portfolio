<script setup lang="ts">
/**
 * Published case studies (`/api/pm/public/`) as a deck: each project is a full-width plate
 * that sticks under the bar, and the next one slides over it while it sinks back.
 */
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import ProjectCover from '../ProjectCover.vue'
import { canAnimate, gsap, ScrollTrigger } from './motion'
import { loadCases, useSite } from './site'

const { cases, casesState } = useSite()
const broken = ref(new Set<string>())
const root = ref<HTMLElement | null>(null)
let ctx: gsap.Context | undefined

const year = (c: { start_date: string | null; published_at: string | null }) => (c.start_date ?? c.published_at ?? '').slice(0, 4)

/** A plate sinks while the next one covers it. The `.at` markers are in normal flow, so they measure correctly; slots are sticky. */
async function stack() {
  ctx?.revert()
  if (!canAnimate || !root.value) return
  await nextTick()
  ctx = gsap.context(() => {
    const marks = gsap.utils.toArray<HTMLElement>('.at')
    gsap.utils.toArray<HTMLElement>('.plate').slice(0, -1).forEach((plate, i) => {
      gsap.to(plate, {
        scale: 0.95,
        opacity: 0.45,
        ease: 'none',
        scrollTrigger: { trigger: marks[i + 1], start: 'top 90%', end: 'top 15%', scrub: true },
      })
    })
  }, root.value)
  ScrollTrigger.refresh()
}

onMounted(() => watch(cases, stack, { immediate: true }))
onBeforeUnmount(() => ctx?.revert())
</script>

<template>
  <section id="projects" ref="root" class="work" aria-labelledby="projects-title">
    <div class="wrap">
      <header class="lead">
        <h2 id="projects-title">Work you can walk through.</h2>
        <p class="intro">Real projects, published by the teams that built them.</p>
      </header>

      <p v-if="casesState === 'failed'" class="state" role="alert">
        We couldn’t load our projects.
        <button type="button" class="link" @click="loadCases">Try again</button>
      </p>
      <p v-else-if="casesState === 'ready' && !cases.length" class="state">Case studies are on their way.</p>

      <div class="deck">
        <template v-for="(c, i) in cases" :key="c.slug">
          <i class="at" aria-hidden="true" />
          <article class="slot" :style="{ '--i': i }">
          <RouterLink :to="`/work/${c.slug}`" class="plate" :aria-label="`${c.name}: read the case study`">
            <div class="words">
              <h3>{{ c.name }}</h3>
              <p v-if="c.tagline" class="text">{{ c.tagline }}</p>
              <ul v-if="c.tech.length" class="tech" aria-label="Built with">
                <li v-for="t in c.tech.slice(0, 6)" :key="t">{{ t }}</li>
              </ul>
              <p class="go"><b>Read the case study</b><span v-if="year(c)">{{ year(c) }}</span></p>
            </div>
            <div class="shot">
              <img v-if="c.cover && !broken.has(c.slug)" :src="c.cover" :alt="''" loading="lazy" @error="broken.add(c.slug)" />
              <ProjectCover v-else :variant="i" />
            </div>
          </RouterLink>
          </article>
        </template>
      </div>

      <RouterLink v-if="cases.length" to="/work" class="btn">All case studies</RouterLink>
    </div>
  </section>
</template>

<style scoped>
.work {
  padding-block: clamp(72px, 10vw, 140px);
}
.lead {
  display: grid;
  gap: 18px;
  margin-bottom: clamp(32px, 4vw, 60px);
}
.lead h2 {
  margin: 0;
}

.at {
  display: block;
}
/* Every plate sticks a little lower than the one before, so the deck's edges stay visible. */
.slot {
  position: sticky;
  top: calc(84px + var(--i) * 12px);
  padding-bottom: clamp(20px, 3vw, 40px);
}
.plate {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.35fr);
  min-height: min(66svh, 560px);
  overflow: hidden;
  border-radius: 16px;
  background: var(--sheet);
  color: var(--fg);
  text-decoration: none;
  transform-origin: 50% 0;
}
.words {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: clamp(24px, 3.4vw, 52px);
}
h3 {
  margin: 0;
  font-size: clamp(30px, 3.4vw, 54px);
  line-height: 1.02;
  letter-spacing: -0.025em;
}
.text {
  max-width: 40ch;
  margin: 16px 0 0;
  font-size: clamp(16px, 1.25vw, 19px);
  line-height: 1.55;
  color: var(--dim);
}
.tech {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin: 18px 0 0;
  padding: 0;
  list-style: none;
  font-size: 15px;
  color: var(--dim);
}
.go {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 18px;
  margin: 28px 0 0;
  color: var(--dim);
}
.go b {
  font-weight: 600;
  color: var(--fg);
  text-decoration: underline;
  text-decoration-thickness: 1px;
  text-underline-offset: 0.25em;
}
.plate:hover .go b {
  text-decoration-thickness: 2px;
}

.shot {
  position: relative;
  overflow: hidden;
}
.shot img,
.shot :deep(canvas),
.shot :deep(svg) {
  position: absolute;
  inset: 0;
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.state {
  margin: 0 0 32px;
  font-size: 18px;
  color: var(--dim);
}
.state button {
  margin-left: 8px;
}

@media (max-width: 860px) {
  .plate {
    grid-template-columns: minmax(0, 1fr);
    min-height: 0;
  }
  .shot {
    order: -1;
    aspect-ratio: 16 / 10;
  }
}
/* Short screens can't hold a whole plate: let the deck scroll as a plain list. */
@media (max-height: 560px) {
  .slot {
    position: static;
  }
}
</style>
