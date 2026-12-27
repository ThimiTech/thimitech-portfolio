<script setup lang="ts">
import { christmas, newYear } from "../components/winter/season"
import FireworkSky from "../components/newyear/FireworkSky.vue"
import SeasonMenu from "../components/winter/SeasonMenu.vue"
import { computed, onBeforeUnmount, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import BrandMark from "../components/BrandMark.vue";
import SpinningGlobe from "../components/site/SpinningGlobe.vue";
import AuthForm from "../components/auth/AuthForm.vue";
import ResetForm from "../components/auth/ResetForm.vue";
import { useTheme } from "../components/app/ui/theme";

const route = useRoute();
const router = useRouter();
const mode = computed<"login" | "signup">(() => (route.name === "register" ? "signup" : "login"));
const reset = computed<"request" | "confirm" | null>(() =>
  route.name === "forgot-password" ? "request" : route.name === "reset-password" ? "confirm" : null,
);
const justReset = computed(() => route.query.reset === "1");
const COPY = {
  request: ["Reset your password", "Enter your work email and we'll send you a link to choose a new password."],
  confirm: ["Choose a new password", "Signing in again is required on every device afterwards."],
} as const;
const fromApp = computed(() => typeof route.query.next === "string" && route.query.next.startsWith("/app"));

// Same theme as the workspace this page leads into.
const { isDark } = useTheme();
watch(isDark, (d) => document.documentElement.classList.toggle("app-dark", d), { immediate: true });
onBeforeUnmount(() => document.documentElement.classList.remove("app-dark"));

function switchMode(m: "login" | "signup") {
  router.replace({ name: m === "signup" ? "register" : "login", query: route.query });
}
</script>

<template>
  <div class="grid min-h-dvh bg-paper font-body text-ink lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
    <!-- Always night outside the window, whatever the theme -->
    <aside class="relative hidden flex-col justify-between overflow-hidden bg-[#0a1440] p-10 text-white lg:flex xl:p-14">
      <FireworkSky v-if="newYear" />
      <div v-else-if="christmas" class="winter-auth" />
      <SpinningGlobe v-else :x="0.62" :y="0.74" :r="0.52" />
      <RouterLink to="/" class="relative flex items-center gap-2.5 self-start rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/70">
        <BrandMark class="h-7 w-auto" />
        <span class="text-xl font-bold tracking-tight">Thimi Tech</span>
      </RouterLink>
      <h2 class="relative mt-10 mb-auto max-w-[13em] font-headline text-[40px] leading-[1.02] font-bold tracking-tight text-balance xl:text-[52px]">Your day, your projects and your people in one place.</h2>
    </aside>

    <!-- Form -->
    <main class="flex flex-col px-5 py-8 sm:px-10">
      <div class="flex items-center justify-between">
        <RouterLink to="/" class="flex items-center gap-2 rounded-md lg:hidden" aria-label="Thimi Tech home">
          <BrandMark class="h-6 w-auto" />
          <span class="text-lg font-bold">Thimi Tech</span>
        </RouterLink>
        <RouterLink to="/" class="ml-auto text-sm text-ink/65 hover:text-ink">Back to website</RouterLink>
        <SeasonMenu class="ml-3" />
      </div>

      <div class="mx-auto my-auto w-full max-w-[400px] py-10">
        <h1 class="text-[30px] leading-tight font-bold tracking-tight">
          {{ reset ? COPY[reset][0] : mode === "signup" ? "Create your account" : "Sign in" }}
        </h1>
        <p class="mt-2 text-[15px] text-ink/70">
          {{
            reset
              ? COPY[reset][1]
              : mode === "signup"
              ? "Applying for a role? Create an account to submit and track your application."
              : fromApp
                ? "Your session has ended or you need to sign in to open that page."
                : "Use the email your team lead or HR registered for you."
          }}
        </p>
        <p v-if="justReset && !reset && mode === 'login'" class="mt-6 rounded-lg border border-moss/30 bg-moss/10 px-3.5 py-2.5 text-sm text-ink" role="status">
          Password updated. Sign in with your new password.
        </p>
        <div class="mt-8">
          <ResetForm v-if="reset" :key="reset" :mode="reset" />
          <AuthForm v-else :mode="mode" id-prefix="page" @switch="switchMode" />
        </div>
      </div>

      <p class="text-center text-xs text-ink/65">Staff accounts are created by HR.</p>
    </main>
  </div>
</template>
