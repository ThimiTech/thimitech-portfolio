<script setup lang="ts">
/** Daylight: the founder's note (text from `/api/org/public/`), what we hold ourselves to, and the open roles (`/api/jobs/`). */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api from '../../api/api'
import { canAnimate, gsap } from './motion'
import { useSite } from './site'

const values = [
  { title: 'Data first', text: 'We check the source, document the schema and fix the gaps before anything is drawn on a map.' },
  { title: 'Built for use', text: 'Maps for the people who open them every day. If it takes training to read, it is not finished.' },
  { title: 'Local context', text: 'Built for Nepal’s geography and the way clients work: patchy signal, mixed data, decisions made in the field.' },
  { title: 'Built to last', text: 'Stable tools over trends, documented handovers, and a platform your team can maintain after we leave.' },
  { title: 'Open by default', text: 'Shared progress, honest timelines and no black boxes. Clients see the work grow and keep the source.' },
  { title: 'People over platforms', text: 'Technology is the tool, not the goal. Every project starts with the person who will use it.' },
]

interface Job { id: number; title: string; employment_type: string; description: string }
const { site } = useSite()
const jobs = ref<Job[]>([])
const jobsLoaded = ref(false)
const photoBroken = ref(false)
const root = ref<HTMLElement | null>(null)
let ctx: gsap.Context | undefined

const words = computed(() => site.value.founder_quote.split(/\s+/).filter(Boolean))
const paragraphs = computed(() => site.value.founder_message.split(/\n\s*\n/).filter((p) => p.trim()))
const initials = computed(() => site.value.founder_name.split(/\s+/).filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase())

onMounted(async () => {
  if (canAnimate && root.value) {
    ctx = gsap.context(() => {
      // The quote inks in word by word as it crosses the screen: one number, read by every word (see .quote span).
      gsap.fromTo('.quote', { '--ink': 0 }, {
        '--ink': 1,
        ease: 'none',
        scrollTrigger: { trigger: '.quote', start: 'top 85%', end: 'bottom 45%', scrub: true },
      })
    }, root.value)
  }
  try {
    const { data } = await api.get<Job[]>('jobs/')
    jobs.value = Array.isArray(data) ? data : []
  } catch {
    /* the empty state below invites an email instead */
  } finally {
    jobsLoaded.value = true
  }
})
onBeforeUnmount(() => ctx?.revert())
</script>

<template>
  <div ref="root">
    <section id="mission" class="band daylight" aria-labelledby="mission-title">
      <div class="wrap letter">
        <figure class="portrait">
          <div class="frame">
            <img v-if="site.founder_photo && !photoBroken" :src="site.founder_photo" :alt="site.founder_name" loading="lazy" @error="photoBroken = true" />
            <span v-else aria-hidden="true">{{ initials }}</span>
          </div>
          <figcaption>
            <strong>{{ site.founder_name }}</strong>
            <span>{{ site.founder_title }}</span>
          </figcaption>
        </figure>

        <div>
          <h2 id="mission-title" class="sr-only">A note from {{ site.founder_name }}, {{ site.founder_title }}</h2>
          <blockquote class="quote" :style="{ '--n': words.length }">
            <span v-for="(w, i) in words" :key="i" :style="{ '--i': i }">{{ w + ' ' }}</span>
          </blockquote>
          <div class="message">
            <p v-for="p in paragraphs" :key="p">{{ p }}</p>
          </div>
        </div>
      </div>
    </section>

    <section class="band held daylight" aria-labelledby="held-title">
      <div class="wrap">
        <h2 id="held-title">What we hold ourselves to</h2>
        <dl class="values">
          <div v-for="v in values" :key="v.title">
            <dt>{{ v.title }}</dt>
            <dd>{{ v.text }}</dd>
          </div>
        </dl>
      </div>
    </section>

    <section id="hiring" class="band daylight" aria-labelledby="hiring-title">
      <div class="wrap roles-grid">
        <div>
          <h2 id="hiring-title">Walk with us.</h2>
          <p class="intro">We look for people who see maps as tools for meaningful impact, and want to shape how Nepal works with its own data.</p>
        </div>
        <ul v-if="jobs.length" class="roles">
          <li v-for="j in jobs" :key="j.id">
            <RouterLink :to="`/apply/${j.id}`">
              <span class="role-title">{{ j.title }}</span>
              <span class="role-type">{{ j.employment_type }}</span>
              <span class="role-text">{{ j.description }}</span>
              <span class="role-go">View and apply</span>
            </RouterLink>
          </li>
        </ul>
        <p v-else-if="jobsLoaded" class="intro">
          No open roles right now. Introduce yourself at <a class="link" :href="`mailto:${site.email}`">{{ site.email }}</a>; we keep good people on file.
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.band {
  padding-block: clamp(64px, 8.5vw, 124px);
}

/* Founder's note */
#mission {
  padding-top: clamp(96px, 13vw, 190px);
}
.letter {
  display: grid;
  grid-template-columns: minmax(0, 0.6fr) minmax(0, 1.6fr);
  align-items: start;
  gap: clamp(28px, 6vw, 96px);
}
.portrait {
  margin: 0;
}
.frame {
  display: grid;
  aspect-ratio: 4 / 5;
  place-items: center;
  overflow: hidden;
  border-radius: 16px;
  background: #1d4fd7;
  font-family: var(--font-headline);
  font-size: clamp(64px, 8vw, 128px);
  font-weight: 700;
  letter-spacing: -0.04em;
  color: #fff;
}
.frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
figcaption {
  display: grid;
  gap: 2px;
  margin-top: 16px;
  font-size: 16px;
  color: var(--dim);
}
figcaption strong {
  font-size: 19px;
  color: var(--fg);
}

.quote {
  --ink: 1;
  margin: 0;
  font-family: var(--font-headline);
  font-size: clamp(32px, 4.3vw, 66px);
  font-weight: 700;
  line-height: 1.06;
  letter-spacing: -0.02em;
  text-wrap: balance;
}
/* word i is fully inked once --ink has passed it; four words are mid-way at any time */
.quote span {
  opacity: calc(0.18 + 0.82 * clamp(0, (var(--ink) * (var(--n) + 4) - var(--i)) / 4, 1));
}
.message {
  max-width: 62ch;
  margin-top: clamp(24px, 3vw, 44px);
}
.message p {
  margin: 0 0 1em;
  font-size: clamp(17px, 1.3vw, 19px);
  line-height: 1.65;
  text-wrap: pretty;
  color: var(--dim);
  white-space: pre-line;
}

.held {
  background: var(--sheet) !important;
}
.held h2,
.roles-grid h2 {
  margin: 0;
}
.values {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: clamp(28px, 3.4vw, 52px) clamp(24px, 4vw, 64px);
  margin: clamp(30px, 4vw, 60px) 0 0;
}
.values dt {
  font-size: 20px;
  font-weight: 700;
}
.values dd {
  margin: 8px 0 0;
  font-size: 17px;
  line-height: 1.55;
  text-wrap: pretty;
  color: var(--dim);
}

/* Open roles */
.roles-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr);
  align-items: start;
  gap: 36px clamp(28px, 6vw, 96px);
}
.roles-grid h2 + .intro {
  max-width: 42ch;
  margin-top: 18px;
}
.roles {
  display: grid;
  gap: 14px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.roles a {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px 20px;
  padding: clamp(20px, 2.2vw, 30px);
  border-radius: 14px;
  background: var(--sheet);
  color: var(--fg);
  text-decoration: none;
  transition: background-color 0.18s ease;
}
.roles a:hover {
  background: color-mix(in oklab, var(--action) 7%, var(--sheet));
}
.role-title {
  font-size: clamp(20px, 1.8vw, 26px);
  font-weight: 700;
  line-height: 1.2;
}
.role-type {
  padding-top: 4px;
  color: var(--dim);
}
.role-text {
  display: -webkit-box;
  grid-column: 1 / -1;
  overflow: hidden;
  max-width: 62ch;
  font-size: 16px;
  line-height: 1.55;
  color: var(--dim);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}
.role-go {
  grid-column: 1 / -1;
  font-weight: 600;
  color: var(--action);
}

@media (max-width: 860px) {
  .letter,
  .roles-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .portrait {
    display: grid;
    grid-template-columns: 104px 1fr;
    align-items: center;
    gap: 18px;
  }
  .frame {
    font-size: 40px;
  }
  figcaption {
    margin: 0;
  }
  .values {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 520px) {
  .values {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
