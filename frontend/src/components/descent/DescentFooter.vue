<script setup lang="ts">
/** The page ends back in orbit: a last call, the site map (profile and recent work from the backend), and the Earth's edge. */
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { canAnimate } from './motion'
import { useSite } from './site'

const { site, cases } = useSite()
const year = new Date().getFullYear()
const socials = computed(() =>
  ([['GitHub', site.value.github], ['LinkedIn', site.value.linkedin], ['YouTube', site.value.youtube], ['Website', site.value.website]] as const).filter(([, url]) => url),
)
const ascend = () => window.scrollTo({ top: 0, behavior: canAnimate ? 'smooth' : 'auto' })
</script>

<template>
  <footer class="foot night">
    <div class="wrap">
      <div class="call">
        <h2>Somewhere on your map is a problem worth solving.</h2>
        <RouterLink to="/#contact" class="btn btn-solid">Start a project</RouterLink>
      </div>

      <div class="cols">
        <div class="about">
          <p class="name">{{ site.name }}</p>
          <p v-if="site.tagline" class="tagline"><template v-for="s in site.tagline.split(/(?<=[.!?])\s+/)" :key="s"><span>{{ s }}</span>{{ ' ' }}</template></p>
          <p>{{ site.address }}</p>
        </div>
        <nav aria-label="Footer">
          <p class="label">Explore</p>
          <RouterLink to="/#services">Services</RouterLink>
          <RouterLink to="/#projects">Work</RouterLink>
          <RouterLink to="/#mission">Founder’s note</RouterLink>
          <RouterLink to="/#hiring">Careers</RouterLink>
          <RouterLink to="/#contact">Contact</RouterLink>
        </nav>
        <nav aria-label="Recent work">
          <p class="label">Recent work</p>
          <RouterLink v-for="c in cases.slice(0, 4)" :key="c.slug" :to="`/work/${c.slug}`">{{ c.name }}</RouterLink>
          <RouterLink to="/work">All case studies</RouterLink>
        </nav>
        <div class="reach">
          <p class="label">Reach us</p>
          <a :href="`mailto:${site.email}`">{{ site.email }}</a>
          <a v-if="site.phone" :href="`tel:${site.phone.replace(/\s+/g, '')}`">{{ site.phone }}</a>
          <a v-for="[name, url] in socials" :key="name" :href="url" target="_blank" rel="noopener">{{ name }}<span class="sr-only"> (opens in a new tab)</span></a>
        </div>
      </div>
      <div class="legal">
        <p>© {{ year }} {{ site.name }}</p>
        <button type="button" class="link" @click="ascend">Back to orbit</button>
      </div>
    </div>

    <!-- The Earth's edge, with a satellite from the first screen passing over it. -->
    <svg class="limb" viewBox="0 0 1440 240" preserveAspectRatio="xMidYMin slice" aria-hidden="true">
      <defs>
        <radialGradient id="df-air" gradientUnits="userSpaceOnUse" cx="720" cy="2480" r="2420">
          <stop offset="0.965" stop-color="#7aaaff" stop-opacity="0.6" />
          <stop offset="0.978" stop-color="#588cff" stop-opacity="0.22" />
          <stop offset="1" stop-color="#588cff" stop-opacity="0" />
        </radialGradient>
        <linearGradient id="df-sea" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#3c74e2" />
          <stop offset="0.8" stop-color="#123281" />
        </linearGradient>
      </defs>
      <circle cx="720" cy="2480" r="2420" fill="url(#df-air)" />
      <circle cx="720" cy="2480" r="2336" fill="url(#df-sea)" />
      <path id="df-orbit" d="M-60 164 A2440 2440 0 0 1 1500 164" fill="none" />
      <g v-if="canAnimate">
        <g>
          <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="16s" repeatCount="indefinite" />
          <path d="M-24-6h17v12h-17zM7-6h17v12h-17z" fill="#5c8dff" />
          <path d="M-7-1H7v2H-7z" fill="#c9dcff" />
          <path d="M-4-6h8v12h-8z" fill="#fff" />
          <path d="M-4-12a4.5 4.5 0 0 0 8 0" fill="none" stroke="#fff" stroke-width="1.6" />
        </g>
        <animateMotion dur="34s" repeatCount="indefinite"><mpath href="#df-orbit" /></animateMotion>
      </g>
    </svg>
  </footer>
</template>

<style scoped>
.foot {
  position: relative;
  overflow: hidden;
  padding-top: clamp(80px, 9vw, 140px);
}
.call {
  display: grid;
  justify-items: start;
  gap: clamp(24px, 3vw, 40px);
}
.call h2 {
  max-width: 13em;
  margin: 0;
}
.cols {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) repeat(3, minmax(0, 1fr));
  gap: 40px clamp(20px, 3vw, 56px);
  margin-top: clamp(64px, 8vw, 120px);
}
.cols p {
  margin: 0;
}
.about {
  display: grid;
  align-content: start;
  gap: 8px;
  max-width: 34ch;
  line-height: 1.55;
  color: var(--dim);
}
.name {
  font-size: 20px;
  font-weight: 700;
  color: var(--fg);
}
.tagline {
  max-width: 12em;
  font: 700 clamp(26px, 2.3vw, 34px) / 1.05 var(--font-headline);
  letter-spacing: -0.02em;
  text-wrap: balance;
  color: var(--action);
}
.tagline span {
  display: inline-block; /* wrap between sentences, not inside one */
}
.cols nav,
.reach {
  display: grid;
  align-content: start;
  justify-items: start;
  gap: 4px;
}
.cols .label {
  margin-bottom: 4px;
  font-size: 15px;
  color: var(--dim);
}
.cols a {
  padding-block: 4px;
  color: var(--fg);
  text-decoration: none;
  overflow-wrap: anywhere;
}
.cols a:hover {
  text-decoration: underline;
  text-underline-offset: 0.25em;
}
.legal {
  display: flex;
  justify-content: space-between;
  gap: 24px;
  margin-top: clamp(40px, 5vw, 72px);
  font-size: 15px;
  color: var(--dim);
}
.legal p {
  margin: 0;
}
.limb {
  display: block;
  width: 100%;
  height: clamp(150px, 17vw, 260px);
}

@media (max-width: 860px) {
  .cols {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .about {
    grid-column: 1 / -1;
  }
}
</style>
