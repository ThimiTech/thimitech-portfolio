<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useRoute, RouterLink } from "vue-router";
import api from "../api/api";
import { useAuth } from "../stores/auth";
import PublicPage from "../components/site/PublicPage.vue";

const route = useRoute();
const { isLoggedIn, openLogin } = useAuth();

const jobId = Number(route.params.jobId);

// What is being applied for. The form still works if this can't be read.
const job = ref<{ title: string; employment_type: string; description: string } | null>(null);
onMounted(async () => {
  try {
    job.value = (await api.get(`jobs/${jobId}/`)).data;
  } catch {
    /* keep the general heading */
  }
});

const form = reactive({
  name: "",
  phone: "",
  address: "",
  cover_letter: "",
});

const cvFile = ref<File | null>(null);
const submitting = ref(false);
const error = ref("");
const success = ref(false);

function onFileChange(e: Event) {
  const target = e.target as HTMLInputElement;
  cvFile.value = target.files?.[0] ?? null;
}

// Turns the backend's error response into a readable message
function readError(data: unknown): string {
  if (!data) return "";
  if (typeof data === "string") return data;
  if (typeof data === "object") {
    const d = data as Record<string, unknown>;
    if (typeof d.error === "string") return d.error;
    if (typeof d.detail === "string") return d.detail;
    return Object.entries(d)
      .map(([field, msgs]) => `${field}: ${Array.isArray(msgs) ? msgs.join(" ") : msgs}`)
      .join(" | ");
  }
  return "";
}

async function submitApplication() {
  error.value = "";

  if (!isLoggedIn.value) {
    error.value = "Please sign in to apply for this position.";
    openLogin();
    return;
  }

  if (!cvFile.value) {
    error.value = "Please attach your CV.";
    return;
  }

  submitting.value = true;

  const data = new FormData();
  data.append("job", String(jobId));
  data.append("name", form.name);
  data.append("phone", form.phone);
  data.append("address", form.address);
  data.append("cover_letter", form.cover_letter);
  data.append("cv", cvFile.value);

  try {
    // No manual Content-Type: axios/browser sets multipart + boundary itself
    await api.post("jobs/apply/", data);
    success.value = true;
  } catch (e) {
    const err = e as { response?: { status?: number; data?: unknown } };

    if (err.response?.status === 401) {
      error.value = "Your session has expired. Please sign in again.";
      openLogin();
    } else {
      error.value =
        readError(err.response?.data) ||
        "Could not reach the server. Please try again.";
    }
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <PublicPage>
    <div class="wrap apply">
      <div v-if="success" class="sent" role="status">
        <h1 class="page-title">Application sent</h1>
        <p class="intro">Thank you for applying. We read every application and reply within two working days.</p>
        <RouterLink to="/" class="btn btn-solid">Back to home</RouterLink>
      </div>

      <template v-else>
        <header>
          <RouterLink to="/#hiring" class="link">All open roles</RouterLink>
          <h1 class="page-title">{{ job?.title ?? "Apply for this position" }}</h1>
          <p v-if="job" class="type">{{ job.employment_type }}</p>
          <p v-if="job" class="intro about">{{ job.description }}</p>
          <p v-else class="intro about">Fill in your details below. We'll get back to you within two working days.</p>
        </header>

        <div>
          <div v-if="!isLoggedIn" class="gate">
            <p>You need an account to apply, so you can follow your application.</p>
            <button type="button" class="btn btn-small" @click="openLogin">Sign in or register</button>
          </div>

          <form @submit.prevent="submitApplication">
            <label class="f"><span>Full name</span><input v-model="form.name" type="text" required autocomplete="name" /></label>
            <label class="f"><span>Phone number</span><input v-model="form.phone" type="tel" required maxlength="20" autocomplete="tel" /></label>
            <label class="f wide"><span>Address</span><input v-model="form.address" type="text" required autocomplete="street-address" /></label>
            <label class="f wide"><span>Cover letter</span><textarea v-model="form.cover_letter" rows="7" required /></label>
            <label class="f wide">
              <span>CV <i>PDF or Word</i></span>
              <input type="file" accept=".pdf,.doc,.docx" required @change="onFileChange" />
            </label>
            <p v-if="error" class="error wide" role="alert">{{ error }}</p>
            <button type="submit" :disabled="submitting" class="btn btn-solid">{{ submitting ? "Sending…" : "Send application" }}</button>
          </form>
        </div>
      </template>
    </div>
  </PublicPage>
</template>

<style scoped>
.apply {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
  align-items: start;
  gap: 40px clamp(32px, 6vw, 96px);
}
.page-title {
  margin-top: 18px;
  font-size: clamp(36px, 4.4vw, 64px);
}
.type {
  margin: 14px 0 0;
  font-weight: 600;
}
.about {
  margin-top: 14px;
  white-space: pre-line;
}
.sent {
  display: grid;
  grid-column: 1 / -1;
  justify-items: start;
  gap: 20px;
}
.gate {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 20px;
  margin-bottom: 28px;
  padding: 16px 18px;
  border-radius: 12px;
  background: color-mix(in oklab, var(--action) 9%, var(--bg));
}
.gate p {
  margin: 0;
  max-width: 34ch;
  line-height: 1.45;
}
form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px;
}
.wide {
  grid-column: 1 / -1;
}
input[type="file"]::file-selector-button {
  margin-right: 14px;
  padding: 7px 12px;
  border: 0;
  border-radius: 8px;
  background: color-mix(in oklab, var(--action) 12%, var(--bg));
  font: 600 15px var(--font-body);
  color: var(--action);
  cursor: pointer;
}
.error {
  margin: 0;
  color: var(--error);
}
form .btn {
  justify-self: start;
}
@media (max-width: 860px) {
  .apply,
  form {
    grid-template-columns: minmax(0, 1fr);
  }
  form .btn {
    justify-self: stretch;
  }
}
</style>
