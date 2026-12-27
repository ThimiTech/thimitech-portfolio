<script setup lang="ts">
import SeasonMenu from "../winter/SeasonMenu.vue"
/** The one public header: section links that work from any page, the way into the workspace, and a menu on phones. */
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useAuth } from '../../stores/auth'
import BrandMark from '../BrandMark.vue'
import Login from '../Login.vue'

const { isLoggedIn, user, userEmail, loginOpen, closeLogin, logout, fetchMe, hasRole } = useAuth()
const route = useRoute()
const router = useRouter()
const open = ref(false)
const toggle = ref<HTMLButtonElement | null>(null)

const LINKS = [
  ['Services', '/#services'],
  ['Work', '/#projects'],
  ['Founder', '/#mission'],
  ['Careers', '/#hiring'],
  ['Contact', '/#contact'],
] as const

// Someone signed in without staff access was sent back here from /app.
const denied = computed(() => route.query.denied === '1')
function dismiss() {
  const query = { ...route.query }
  delete query.denied
  router.replace({ query })
}
function escape() {
  if (!open.value) return
  open.value = false
  toggle.value?.focus()
}
watch(() => route.fullPath, () => (open.value = false))
onMounted(() => {
  if (isLoggedIn.value && !user.value) fetchMe()
})
</script>

<template>
  <header class="bar" :class="{ open }" @keydown.esc="escape">
    <div class="row">
      <RouterLink to="/#home" class="brand"><BrandMark class="logo" />Thimi Tech</RouterLink>
      <nav id="site-menu" aria-label="Main">
        <RouterLink v-for="[label, to] in LINKS" :key="to" :to="to" @click="open = false">{{ label }}</RouterLink>
        <button v-if="isLoggedIn" type="button" @click="logout()">Sign out</button>
      </nav>
      <SeasonMenu />
      <RouterLink v-if="hasRole('employee')" to="/app" class="btn btn-small">Workspace</RouterLink>
      <RouterLink v-else-if="!isLoggedIn" to="/login" class="btn btn-small">Sign in</RouterLink>
      <button ref="toggle" type="button" class="toggle" :aria-expanded="open" aria-controls="site-menu" :aria-label="open ? 'Close menu' : 'Open menu'" @click="open = !open">
        <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path :d="open ? 'M18 6 6 18M6 6l12 12' : 'M4 8h16M4 16h16'" /></svg>
      </button>
    </div>
    <div v-if="denied" role="alert" class="denied">
      <p>The workspace is for staff. Your account ({{ userEmail || 'guest' }}) doesn’t have access yet. Ask HR if you were recently hired.</p>
      <button type="button" class="link" @click="dismiss">Dismiss</button>
    </div>
  </header>
  <Login :open="loginOpen" @close="closeLogin" />
</template>

<style scoped>
.bar {
  position: fixed;
  inset: 0 0 auto;
  z-index: 50;
  background: color-mix(in oklab, var(--bg) 92%, transparent);
  color: var(--fg);
  transition: background-color 0.25s ease, color 0.25s ease;
}
.row {
  display: flex;
  width: var(--wrap);
  min-height: 68px;
  align-items: center;
  gap: 12px 28px;
  margin-inline: auto;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-right: auto;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: inherit;
  text-decoration: none;
}
.logo {
  height: 25px;
}
nav {
  display: flex;
  gap: 28px;
}
nav a,
nav button {
  padding: 10px 0;
  border: 0;
  background: none;
  font: 500 16px/1.2 var(--font-body);
  color: var(--dim);
  text-decoration: none;
  cursor: pointer;
}
nav a:hover,
nav button:hover {
  color: var(--fg);
  text-decoration: underline;
  text-underline-offset: 0.4em;
}
.toggle {
  display: none;
  width: 44px;
  height: 44px;
  place-items: center;
  margin-right: -10px;
  border: 0;
  background: none;
  color: inherit;
  cursor: pointer;
}
.denied {
  display: flex;
  width: var(--wrap);
  align-items: baseline;
  justify-content: space-between;
  gap: 20px;
  margin: 0 auto;
  padding-bottom: 14px;
  font-size: 15px;
  line-height: 1.5;
}
.denied p {
  margin: 0;
}

@media (max-width: 1050px) {
  .row {
    flex-wrap: wrap;
    min-height: 60px;
    gap: 0 8px;
  }
  .toggle {
    display: grid;
  }
  nav {
    display: none;
    order: 4;
    flex: 1 0 100%;
    flex-direction: column;
    gap: 0;
    padding-bottom: 16px;
  }
  .open nav {
    display: flex;
  }
  .bar.open {
    background: var(--bg);
    box-shadow: 0 16px 32px rgb(10 20 64 / 0.22);
  }
  nav a,
  nav button {
    padding: 13px 0;
    border-top: 1px solid var(--line);
    font-size: 19px;
    text-align: left;
    color: var(--fg);
  }
}
/* The narrowest phones: keep the brand, theme, sign-in and menu buttons on one line. */
@media (max-width: 370px) {
  .row {
    column-gap: 4px;
  }
  .brand {
    gap: 6px;
    font-size: 17px;
  }
  .row .btn-small {
    padding-inline: 10px;
    font-size: 14px;
  }
}
</style>
